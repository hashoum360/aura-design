"""Door layouts. All geometry is expressed in tenths of a millimetre."""


class InvalidFront(ValueError):
    pass


def build(result, data, opts, number, tenths, panels, extra, totals):
    mode = data.get("front_mode", "equal")
    if mode == "equal":
        return
    if mode not in ("hinged", "sliding"):
        raise InvalidFront
    v = result["inputs"]
    w, h, s = v["width"], v["height"], v["side"]
    sections = result["interior"]["sections"]
    gap = number("gap")
    thickness = number("door_thickness")
    if not thickness or not 0 < gap < s:
        raise InvalidFront
    settings = {"front_mode": mode}
    leaves = []
    conflicts = []

    def read(key):
        settings[key] = data.get(key, "")
        return tenths(settings[key])

    def leaf(x, width, height, top, bay, side, track=0):
        if width <= 0 or height <= 0 or x < 0 or x + width > w:
            raise InvalidFront
        extra("door", height, width, thickness, 1, "H × W")
        panel = panels.pop("door")
        if bay:
            panel["destinations"] = [bay]
        panels["door", len(leaves)] = panel
        leaves.append(
            dict(
                x=x,
                width=width,
                height=height,
                top=top,
                bay=bay,
                side=side,
                track=track,
            )
        )

    if mode == "sliding":
        overlap = read("overlap")
        deduction = read("track_deduction")
        spacing = read("track_gap")
        span = w - 2 * gap
        width, rem = divmod(span + overlap, 2)
        height = h - deduction
        if rem or not 0 < overlap < span or not 0 < deduction < h or not spacing:
            raise InvalidFront
        leaf(gap, width, height, deduction // 2, None, "left", 0)
        leaf(w - gap - width, width, height, deduction // 2, None, "right", 1)
        totals.update(tracks=2 * span, rollers=2)
        # Both panels can stack at either end. A drawer must clear one entire stack.
        x = s
        for i, row in enumerate(sections, 1):
            if row["drawers"]:
                margin = min(number("drawer_gap"), number("slide"))
                if (
                    x + margin <= gap + width
                    and x + row["width"] - margin >= w - gap - width
                ):
                    conflicts.append(i)
            x += row["width"] + s
    else:
        height = h - 2 * gap
        cursor = 0
        for i, row in enumerate(sections, 1):
            key = f"bay_{i}_door"
            choice = data.get(key, "open")
            if choice not in ("open", "left", "right", "pair"):
                raise InvalidFront
            settings[key] = choice
            # Allocate the seam evenly over the shared divider.
            end = (
                w
                if i == len(sections)
                else cursor + row["width"] + s + (s // 2 if i == 1 else 0)
            )
            start = gap if i == 1 else cursor + (gap - gap // 2)
            stop = end - (gap if i == len(sections) else gap // 2)
            cursor = end
            if choice == "open":
                continue
            if row["drawers"]:
                projection = read("hinge_projection")
                if projection >= min(number("drawer_gap"), number("slide")):
                    conflicts.append(i)
            if choice == "pair":
                width, rem = divmod(stop - start - gap, 2)
                if rem:
                    raise InvalidFront
                leaf(start, width, height, gap, i, "left")
                leaf(start + width + gap, width, height, gap, i, "right")
            else:
                leaf(start, stop - start, height, gap, i, choice)
        if not leaves:
            raise InvalidFront
        threshold, low, high = map(number, ("threshold", "low", "high"))
        if not threshold or high < low:
            raise InvalidFront
        totals["hinges"] = len(leaves) * (low if height <= threshold else high)
    opts["doors"] = str(len(leaves))
    result["front"] = dict(
        mode=mode, settings=settings, leaves=leaves, conflicts=conflicts
    )

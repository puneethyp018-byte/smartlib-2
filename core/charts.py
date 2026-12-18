"""Tiny server-side SVG chart builders (no JavaScript libraries needed)."""
import math

W, H, PAD_L, PAD_B, PAD_T = 640, 220, 34, 26, 12


def line_chart(labels, series, ticks=4):
    """series: list of lists (same length as labels). Returns geometry for the template."""
    top = max((max(s) for s in series if s), default=0)
    step = max(1, math.ceil(top / ticks)) if top else 1
    top = step * ticks
    n = len(labels)
    plot_w, plot_h = W - PAD_L - 8, H - PAD_B - PAD_T

    def xy(i, v):
        x = PAD_L + (plot_w * i / (n - 1) if n > 1 else 0)
        y = PAD_T + plot_h - (plot_h * v / top)
        return round(x, 1), round(y, 1)

    paths = []
    for values in series:
        pts = [xy(i, v) for i, v in enumerate(values)]
        line = smooth(pts)
        area = f"{line} L{pts[-1][0]},{PAD_T + plot_h} L{pts[0][0]},{PAD_T + plot_h} Z"
        paths.append({"line": line, "area": area, "last": pts[-1]})
    grid = [{"y": round(PAD_T + plot_h - plot_h * k / ticks, 1), "label": step * k} for k in range(ticks + 1)]
    every = max(1, n // 6)
    xlabels = [{"x": xy(i, 0)[0], "label": lab} for i, lab in enumerate(labels) if i % every == 0 or i == n - 1]
    return {"w": W, "h": H, "paths": paths, "grid": grid, "xlabels": xlabels, "x0": PAD_L, "x1": W - 8,
            "base": PAD_T + plot_h}


def donut(parts, r=56, width=18):
    """parts: list of (label, value, colour). Returns arcs as stroke-dasharray segments."""
    total = sum(v for _, v, _ in parts) or 1
    circ = 2 * math.pi * r
    offset, arcs = 0.0, []
    for label, value, colour in parts:
        length = circ * value / total
        arcs.append({"label": label, "value": value, "colour": colour, "dash": f"{length:.2f} {circ - length:.2f}",
                     "offset": f"{-offset:.2f}", "pct": round(value * 100 / total)})
        offset += length
    return {"r": r, "width": width, "arcs": arcs, "total": total, "size": (r + width) * 2}


def smooth(points):
    """Catmull-Rom spline through points, as an SVG cubic path."""
    if len(points) < 3:
        return "M" + " L".join(f"{x},{y}" for x, y in points)
    d = f"M{points[0][0]},{points[0][1]}"
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i else points[i]
        p1, p2 = points[i], points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        c1 = (round(p1[0] + (p2[0] - p0[0]) / 6, 1), round(p1[1] + (p2[1] - p0[1]) / 6, 1))
        c2 = (round(p2[0] - (p3[0] - p1[0]) / 6, 1), round(p2[1] - (p3[1] - p1[1]) / 6, 1))
        d += f" C{c1[0]},{c1[1]} {c2[0]},{c2[1]} {p2[0]},{p2[1]}"
    return d


def sparkline(values, w=120, h=36):
    top = max(values) or 1
    n = len(values)
    pts = [(round(w * i / (n - 1), 1), round(h - 3 - (h - 6) * v / top, 1)) for i, v in enumerate(values)]
    line = smooth(pts)
    return {"w": w, "h": h, "line": line, "area": f"{line} L{w},{h} L0,{h} Z"}

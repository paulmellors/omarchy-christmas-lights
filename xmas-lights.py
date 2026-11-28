#!/usr/bin/env python3
"""
xmas-lights: twinkling Christmas lights around the screen edge + falling snow.

A transparent, click-through, always-on-top Wayland overlay (wlr-layer-shell),
so it works on Hyprland / Omarchy. One overlay is created per monitor.

Run via the `xmas-toggle` wrapper (it sets LD_PRELOAD, which gtk4-layer-shell
needs when used from Python). Stop it with SIGTERM / `xmas-toggle`.
"""
import argparse
import math
import random
import signal
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gtk, Gdk, GLib  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402
import cairo  # noqa: E402

COLORS = [
    (1.00, 0.15, 0.15),  # red
    (0.10, 0.85, 0.25),  # green
    (0.20, 0.45, 1.00),  # blue
    (1.00, 0.80, 0.15),  # yellow
    (1.00, 0.45, 0.90),  # pink
    (0.20, 0.90, 0.95),  # cyan
]

MARGIN = 5  # px from the screen edge to the wire


def quad_point(a, c, b, t):
    u = 1 - t
    return (
        u * u * a[0] + 2 * u * t * c[0] + t * t * b[0],
        u * u * a[1] + 2 * u * t * c[1] + t * t * b[1],
    )


class Overlay(Gtk.Window):
    def __init__(self, app, monitor, args):
        super().__init__(application=app)
        self.args = args
        self.size = (0, 0)
        self.bulbs = []
        self.segments = []
        self.flakes = []
        self.t = 0.0
        self.last = time.monotonic()

        # --- layer shell setup (must happen before the window is shown) ---
        LayerShell.init_for_window(self)
        LayerShell.set_namespace(self, "xmas-lights")
        LayerShell.set_layer(self, LayerShell.Layer.OVERLAY)
        LayerShell.set_monitor(self, monitor)
        for edge in (
            LayerShell.Edge.TOP,
            LayerShell.Edge.BOTTOM,
            LayerShell.Edge.LEFT,
            LayerShell.Edge.RIGHT,
        ):
            LayerShell.set_anchor(self, edge, True)
        LayerShell.set_exclusive_zone(self, -1)  # ignore bars, cover everything
        LayerShell.set_keyboard_mode(self, LayerShell.KeyboardMode.NONE)

        self.add_css_class("xmas")
        self.set_decorated(False)

        self.area = Gtk.DrawingArea()
        self.area.set_hexpand(True)
        self.area.set_vexpand(True)
        self.area.set_draw_func(self.draw)
        self.set_child(self.area)

        # Click-through: empty input region.
        self.connect("realize", self.make_click_through)
        self.connect("map", self.make_click_through)

        GLib.timeout_add(33, self.tick)  # ~30 fps

    def make_click_through(self, *_):
        surface = self.get_surface()
        if surface is not None:
            surface.set_input_region(cairo.Region())

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------
    def build(self, w, h):
        self.size = (w, h)
        sp = self.args.spacing
        segs = []

        def edge(p0, p1, nx, ny):
            length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            n = max(1, round(length / sp))
            for i in range(n):
                a, b = i / n, (i + 1) / n
                A = (p0[0] + (p1[0] - p0[0]) * a, p0[1] + (p1[1] - p0[1]) * a)
                B = (p0[0] + (p1[0] - p0[0]) * b, p0[1] + (p1[1] - p0[1]) * b)
                mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
                sag = sp * 0.16
                C = (mid[0] + nx * sag * 2, mid[1] + ny * sag * 2)
                segs.append((A, C, B, math.atan2(ny, nx)))

        m = MARGIN
        edge((m, m), (w - m, m), 0, 1)                    # top
        edge((w - m, m), (w - m, h - m), -1, 0)           # right
        edge((w - m, h - m), (m, h - m), 0, -1)           # bottom
        edge((m, h - m), (m, m), 1, 0)                    # left
        self.segments = segs

        self.bulbs = []
        idx = 0
        for A, C, B, ang in segs:
            for t in (0.2, 0.5, 0.8):
                x, y = quad_point(A, C, B, t)
                self.bulbs.append(
                    {
                        "x": x,
                        "y": y,
                        "ang": ang,
                        "color": COLORS[idx % len(COLORS)],
                        "phase": random.uniform(0, math.tau),
                        "speed": random.uniform(1.2, 3.2),
                    }
                )
                idx += 1

        self.flakes = [self.new_flake(w, h, True) for _ in range(self.args.snow)]

    def new_flake(self, w, h, anywhere=False):
        r = random.choice((1.2, 1.5, 2.0, 2.5, 3.2, 4.0))
        return {
            "x": random.uniform(0, w),
            "y": random.uniform(-h, h) if anywhere else random.uniform(-40, -r),
            "r": r,
            "vy": 25 + r * 14 + random.uniform(-6, 6),
            "phase": random.uniform(0, math.tau),
            "sway": random.uniform(10, 30),
        }

    # ------------------------------------------------------------------
    # animation
    # ------------------------------------------------------------------
    def tick(self):
        now = time.monotonic()
        dt = min(now - self.last, 0.1)
        self.last = now
        self.t += dt

        w, h = self.size
        if w and h and not self.args.no_snow:
            for f in self.flakes:
                f["y"] += f["vy"] * dt
                f["x"] += math.sin(self.t * 0.7 + f["phase"]) * f["sway"] * dt
                if f["y"] > h + 5 or f["x"] < -20 or f["x"] > w + 20:
                    f.update(self.new_flake(w, h))
        self.area.queue_draw()
        return True

    # ------------------------------------------------------------------
    # drawing
    # ------------------------------------------------------------------
    def draw(self, area, cr, w, h):
        if (w, h) != self.size:
            self.build(w, h)

        if not self.args.no_snow:
            self.draw_snow(cr)
        if not self.args.no_lights:
            self.draw_lights(cr)

    def draw_snow(self, cr):
        for f in self.flakes:
            alpha = 0.55 + f["r"] * 0.09
            cr.set_source_rgba(1, 1, 1, min(alpha, 0.95))
            cr.arc(f["x"], f["y"], f["r"], 0, math.tau)
            cr.fill()

    def draw_lights(self, cr):
        # wire
        cr.set_source_rgba(0.04, 0.16, 0.08, 0.95)
        cr.set_line_width(2.0)
        for A, C, B, _ in self.segments:
            c1 = (A[0] + 2 / 3 * (C[0] - A[0]), A[1] + 2 / 3 * (C[1] - A[1]))
            c2 = (B[0] + 2 / 3 * (C[0] - B[0]), B[1] + 2 / 3 * (C[1] - B[1]))
            cr.move_to(*A)
            cr.curve_to(*c1, *c2, *B)
        cr.stroke()

        for b in self.bulbs:
            wave = 0.5 + 0.5 * math.sin(self.t * b["speed"] + b["phase"])
            level = 0.25 + 0.75 * wave ** 1.5
            r, g, bl = b["color"]

            cr.save()
            cr.translate(b["x"], b["y"])
            cr.rotate(b["ang"] - math.pi / 2)

            # glow
            grad = cairo.RadialGradient(0, 13, 2, 0, 13, 30)
            grad.add_color_stop_rgba(0, r, g, bl, 0.55 * level)
            grad.add_color_stop_rgba(1, r, g, bl, 0)
            cr.set_source(grad)
            cr.arc(0, 13, 30, 0, math.tau)
            cr.fill()

            # socket
            cr.set_source_rgba(0.06, 0.2, 0.1, 1)
            cr.rectangle(-2.6, -1, 5.2, 8)
            cr.fill()

            # bulb body
            cr.save()
            cr.translate(0, 13)
            cr.scale(5, 7)
            cr.arc(0, 0, 1, 0, math.tau)
            cr.restore()
            cr.set_source_rgba(r * level, g * level, bl * level, 1)
            cr.fill()

            # highlight
            cr.save()
            cr.translate(-1.6, 10.5)
            cr.scale(1.4, 2.2)
            cr.arc(0, 0, 1, 0, math.tau)
            cr.restore()
            cr.set_source_rgba(1, 1, 1, 0.55 * level)
            cr.fill()

            cr.restore()


def main():
    ap = argparse.ArgumentParser(description="Christmas lights + snow overlay")
    ap.add_argument("--no-snow", action="store_true", help="lights only")
    ap.add_argument("--no-lights", action="store_true", help="snow only")
    ap.add_argument("--snow", type=int, default=150, help="number of flakes")
    ap.add_argument("--spacing", type=int, default=130, help="px between wire anchors")
    args = ap.parse_args()

    css = Gtk.CssProvider()
    data = "window.xmas, window.xmas * { background: transparent; }"
    try:
        css.load_from_string(data)
    except AttributeError:
        css.load_from_data(data.encode())

    app = Gtk.Application(application_id="local.xmaslights")

    def on_activate(app):
        if not LayerShell.is_supported():
            print("wlr-layer-shell is not supported by this compositor")
            app.quit()
            return
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(
            display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        monitors = display.get_monitors()
        for i in range(monitors.get_n_items()):
            Overlay(app, monitors.get_item(i), args).present()

    app.connect("activate", on_activate)

    def stop():
        app.quit()
        return GLib.SOURCE_REMOVE

    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, stop)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, stop)
    app.run(None)


if __name__ == "__main__":
    main()

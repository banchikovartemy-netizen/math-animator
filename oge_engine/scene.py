"""One trusted Manim class for the measured, data-only batch storyboard."""

import json
import os
from pathlib import Path
from manim import Scene, Text, FadeIn, FadeOut, Write, VGroup


class FactoryLesson(Scene):
    def construct(self):
        plan = json.loads(Path(os.environ["OGE_SCENE_PLAN"]).read_text())
        self.camera.background_color = plan["background"]

        def label(value, y, size, color):
            obj = Text(value, font=plan["font"], font_size=size, color=color)
            obj.scale(min(1, 7.05 / obj.width))
            obj.move_to([-0.4, y, 0])
            return obj

        topic = label(plan["topic"], 6.3, 36, "#FFFFFF")
        header = label(f"ОГЭ   •   № {plan['number']}", 7.15, 32, plan["accent"])
        self.add(header, topic)
        previous = None
        for row, duration in zip(plan["rows"], plan["durations"]):
            import textwrap

            heading = label(row["label"], 3.8, 31, plan["accent"])
            body = label(
                "\n".join(textwrap.wrap(row["caption"], 28)), 1.5, 31, "#FFFFFF"
            )
            value = label(row["formula"] or "Что нужно найти?", -2.6, 42, plan["gold"])
            items = VGroup(heading, body, value)
            for m in items:
                if (
                    abs(m.get_x()) + m.width / 2 > 4
                    or abs(m.get_y()) + m.height / 2 > 7.5
                ):
                    raise ValueError("Границы кадра")
            anim = [FadeIn(heading), FadeIn(body), Write(value)]
            if previous is not None:
                anim.append(FadeOut(previous))
            self.play(*anim, run_time=0.6)
            self.wait(duration - 0.6)
            previous = items

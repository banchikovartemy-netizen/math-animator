"""Optional Manim presentation of the same minimalist, timed lesson."""

import json
import os
from pathlib import Path
import textwrap

from manim import DOWN, VGroup, Scene, Text, FadeIn, TransformMatchingShapes, smooth


class FactoryLesson(Scene):
    def construct(self):
        plan = json.loads(Path(os.environ["OGE_SCENE_PLAN"]).read_text())
        self.camera.background_color = plan["background"]

        def text(value, y, size, color):
            letters = VGroup(
                *[
                    Text(line, font=plan["font"], font_size=size, color=color)
                    for line in textwrap.wrap(value, 29)
                ]
            ).arrange(DOWN, buff=0.15)
            letters.scale(min(1, 7.05 / letters.width, 3.0 / letters.height))
            return letters.move_to([0, y, 0])

        self.add(text(f"ОГЭ № {plan['number']}", 5.95, 32, "#FFFFFF"))
        original = plan["rows"][0]["formula"]
        current = text(original, 0, 66, "#FFFFFF")
        self.add(current)
        pinned = None
        for index, (row, duration) in enumerate(zip(plan["rows"], plan["durations"])):
            if index == 0:
                self.wait(duration)
                continue
            opening = row["formula"] == original and pinned is None
            value = text(
                row["formula"],
                0,
                66 if opening else 54,
                plan["gold"] if row["label"] == "Ответ" else "#FFFFFF",
            )
            moves = [TransformMatchingShapes(current, value)]
            if not opening and pinned is None:
                pinned = text(original, 3.0, 33, "#ABAEB8")
                moves.append(FadeIn(pinned))
            length = min(0.9, duration * 0.8)
            self.play(*moves, run_time=length, rate_func=smooth)
            self.wait(duration - length)
            current = value

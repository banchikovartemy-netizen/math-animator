"""Short, narrated vertical lesson for an OGE percentage problem."""
from pathlib import Path
import json

from manim import *
from animation.components import ACCENT, ExplainedScene

# Keep the vertical camera frame at 9×16 world units for both portrait profiles.
config.frame_height = 16
config.frame_width = 9

ROOT = Path(__file__).resolve().parents[1]
NARRATION = json.loads((ROOT / "examples" / "narration" / "oge_percent.json").read_text())
VOICE_SEGMENTS = {segment["id"]: segment for segment in NARRATION["segments"]}
GOLD = "#FFD166"


def voice_seconds(name):
    segment = VOICE_SEGMENTS[name]
    return segment["duration_frames"] / segment["sample_rate"]


class OGEPercent(ExplainedScene):
    def label(self, value, y, size=32, color=WHITE, width=8.1):
        obj = Text(value, font="DejaVu Sans", font_size=size, color=color)
        if obj.width > width:
            obj.scale_to_fit_width(width)
        obj.move_to([0, y, 0])
        return obj

    def formula_line(self, tex, y, color=WHITE):
        obj = MathTex(tex, color=color)
        if obj.width > 8.1:
            obj.scale_to_fit_width(8.1)
        obj.move_to([0, y, 0])
        return obj

    def play_narration(self, name, animations, run_time=0.85):
        duration = voice_seconds(name)
        self.play(*animations, run_time=run_time)
        self.wait(max(0, duration - run_time))

    def construct(self):
        header = self.label("ОГЭ • ПРИМЕР 1", 7.1, size=34, color=ACCENT)
        kind = self.label("Практическая задача · проценты", 6.35, size=25)
        price = self.label("Цена товара: 1 000 ₽", 5.1, size=37)
        changes = self.label("Сначала +20%, затем −20%", 4.25, size=34)
        question = self.label("Вернётся ли исходная цена?", 3.35,
                              size=31, color=GOLD)
        route = self.formula_line(
            r"1\,000 \longrightarrow +20\% \longrightarrow -20\% \longrightarrow ?",
            2.2,
        )
        route.set_color_by_tex("+20%", ACCENT)
        route.set_color_by_tex("-20%", GOLD)
        intro = [Write(header), FadeIn(kind), Write(price), FadeIn(changes),
                 FadeIn(question, shift=UP * 0.1), FadeIn(route)]
        self.play_narration("intro", intro, run_time=1.5)

        step1 = self.label("ШАГ 1 · ПОВЫШАЕМ НА 20%", 1.9,
                           size=27, color=ACCENT)
        add = self.formula_line(r"20\% \cdot 1\,000 = 200", 1.05)
        raised = self.formula_line(r"1\,000 + 200 = 1\,200", 0.1)
        add.set_color_by_tex(r"1\,000", GOLD)
        raised.set_color_by_tex(r"1\,200", ACCENT)
        self.play_narration("increase", [FadeOut(route), FadeIn(step1), Write(add),
                                             Write(raised)], run_time=1.0)

        step2 = self.label("ШАГ 2 · СКИДКА ОТ НОВОЙ ЦЕНЫ", -1.05,
                           size=26, color=ACCENT)
        discount = self.formula_line(r"20\% \cdot 1\,200 = 240", -1.95)
        final_price = self.formula_line(r"1\,200 - 240 = 960", -2.85)
        discount.set_color_by_tex(r"1\,200", GOLD)
        final_price.set_color_by_tex("960", ACCENT)
        box = SurroundingRectangle(raised, color=GOLD, buff=0.12,
                                   corner_radius=0.08)
        self.play_narration("decrease", [Create(box), FadeIn(step2),
                                              Write(discount),
                                              Write(final_price)],
                            run_time=1.1)

        result = self.label("Итог: 960 ₽", -4.25, size=56, color=ACCENT)
        difference = self.label("На 40 ₽ меньше", -5.15,
                                size=29, color=WHITE)
        percent_change = self.formula_line(r"40 / 1\,000 = 4\%", -6.05,
                                           color=GOLD)
        takeaway = self.label("Следующий процент считают от 1 200 ₽.",
                              -7.05, size=23, color=GOLD)
        old = [price, changes, question, step1, add, raised,
               box, step2, discount, final_price]
        self.play_narration("conclusion", [FadeOut(VGroup(*old)),
                                                FadeIn(result, shift=UP * .15),
                                                FadeIn(difference),
                                                Write(percent_change),
                                                FadeIn(takeaway)],
                            run_time=1.0)
        self.wait(0.7)
        self.check_frame(result, difference, percent_change, takeaway)

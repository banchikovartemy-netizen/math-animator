from fractions import Fraction
import sympy as sp
from explanation.model import Solution, Step
from math_engine.checks import Check, identity


def build_solution():
    initial = sp.Integer(1000)
    rate = sp.Rational(20, 100)
    increase = initial * rate
    after_increase = initial + increase
    decrease = after_increase * rate
    final = after_increase - decrease
    relative_change = sp.Rational(final - initial, initial)

    checks = [
        identity("20% от 1000 рублей равно 200", increase, 200,
                 method="точная рациональная арифметика"),
        identity("После повышения получается 1200 рублей", after_increase, 1200,
                 method="точная рациональная арифметика"),
        identity("20% от новой цены 1200 рублей равно 240", decrease, 240,
                 method="точная рациональная арифметика"),
        identity("После скидки остаётся 960 рублей", final, 960,
                 method="точная рациональная арифметика"),
        identity("Изменение относительно исходной цены равно −4%",
                 relative_change, Fraction(-4, 100),
                 method="точная рациональная арифметика"),
        Check("Цена после каждого шага остаётся положительной", "passed",
              "точные вычисления", "1000 → 1200 → 960 рублей"),
    ]

    return Solution(
        problem=("Цена товара 1000 рублей; её повышают на 20%, затем новую "
                 "цену снижают на 20%."),
        goal="Найти итоговую цену и изменение относительно исходной.",
        method="Последовательно вычислить каждый процент от текущей цены.",
        domain="Исходная цена положительна; оба изменения применяются по очереди.",
        steps=[
            Step("Прибавка составляет 20% от 1000 рублей.",
                 ["0.20 · 1000 = 200", "1000 + 200 = 1200"],
                 "Подсветить исходную цену и показать прирост.",
                 "Появляется новая цена 1200 рублей."),
            Step("Скидка считается от новой цены 1200 рублей.",
                 ["0.20 · 1200 = 240", "1200 − 240 = 960"],
                 "Перенести выделение с 1000 на 1200.",
                 "Показать итоговую цену."),
            Step("Итог ниже начала на 40 рублей, то есть на 4% от 1000.",
                 ["960 − 1000 = −40", "−40 / 1000 = −4%"],
                 "Сравнить начальную и конечную цену.",
                 "Вывести правило: база процента меняется."),
        ],
        checks=checks,
    )

"""Finite author bank. All expressions are constructed from bounded integers."""

from fractions import Fraction
from itertools import accumulate
import sympy as sp

SPEC = "https://doc.fipi.ru/oge/demoversii-specifikacii-kodifikatory/2027/ma_9_2027.zip"
# topic, exam item, title, first teaching cue, second teaching cue
TOPICS = {
    "equations": (
        9,
        "Линейное уравнение",
        "Уберём свободное слагаемое. Для этого вычтем одно и то же число из обеих частей равенства.",
        "Теперь разделим обе части на коэффициент перед неизвестным. Проверить ответ можно подстановкой.",
    ),
    "probability": (
        10,
        "Вероятность",
        "Каждый шар имеет одинаковый шанс оказаться в руке. Сначала посчитаем все возможные исходы.",
        "Благоприятны только красные шары. Делим их количество на общее число шаров и сокращаем дробь.",
    ),
    "progressions": (
        14,
        "Арифметическая прогрессия",
        "Между первым и искомым членами на один переход меньше, чем номер искомого члена.",
        "За каждый переход прибавляется одна и та же разность. Прибавим весь прирост к первому члену.",
    ),
    "roots": (
        8,
        "Квадратные корни",
        "Подкоренные числа неотрицательны. Поэтому произведение двух корней можно записать под одним знаком корня.",
        "Получилось число, которое является полным квадратом. Берём его неотрицательный квадратный корень.",
    ),
    "geometry": (
        15,
        "Теорема Пифагора",
        "У прямоугольного треугольника квадрат гипотенузы равен сумме квадратов катетов. Возведём обе длины в квадрат.",
        "Осталось извлечь корень из суммы. Длина стороны положительна, поэтому выбираем положительное значение.",
    ),
    "fractions": (
        6,
        "Сложение дробей",
        "Чтобы сложить дроби, приведём их к общему знаменателю. Умножим числитель и знаменатель первой дроби на два.",
        "Теперь доли одинакового размера. Складываем числители, сохраняем знаменатель и сокращаем результат, если это возможно.",
    ),
    "powers": (
        8,
        "Свойства степеней",
        "У степеней одинаковое основание. При делении вычитаем показатель знаменателя из показателя числителя.",
        "Основание остаётся прежним. Вычислим степень с полученным показателем и запишем ответ.",
    ),
    "quadratic": (
        9,
        "Квадратное уравнение",
        "Перенесём свободный член в правую часть равенства. Получим уравнение, в котором слева стоит квадрат неизвестного.",
        "При положительной правой части есть два противоположных корня. В условии просят больший, поэтому выбираем положительный.",
    ),
    "functions": (
        12,
        "Расчёт по формуле",
        "Вместо переменной подставим заданное число. Сначала выполняем умножение, как требует порядок действий.",
        "Прибавим постоянное слагаемое к вычисленному произведению. Получим значение выражения при указанном аргументе.",
    ),
    "arithmetic": (
        6,
        "Порядок действий",
        "Сначала вычислим сумму внутри скобок. Внешний множитель пока остаётся прежним.",
        "Теперь умножим сумму на внешний множитель. Проверить результат можно раскрытием скобок.",
    ),
    "inequalities": (
        13,
        "Линейное неравенство",
        "Вычтем свободное слагаемое из обеих частей. Такое преобразование сохраняет направление знака.",
        "Делим на положительный коэффициент. Граница входит в решение, поэтому она и есть наименьшее подходящее целое.",
    ),
}

from . import extended

TOPICS.update(extended.TOPICS)


def task(kind, n):
    if kind not in TOPICS or type(n) is not int or not 1 <= n <= 2000:
        raise ValueError("Неподдерживаемые параметры")
    a, b = n + 2, 2 + n % 7
    p = {
        "equations": f"Решите уравнение {b}x + {a} = {b * a + a}.",
        "probability": f"В мешке {a} красных и {b} синих шаров. Какова вероятность наугад достать красный шар?",
        "progressions": f"Первый член прогрессии равен {a}, разность равна {b}. Найдите шестой член.",
        "roots": f"Вычислите произведение √{2 * a * a} · √2.",
        "geometry": f"Катеты прямоугольного треугольника равны {3 * a} и {4 * a} см. Найдите гипотенузу.",
        "fractions": f"Найдите сумму 1/{a} + 1/{2 * a}.",
        "powers": f"Вычислите {a}⁵ : {a}³.",
        "quadratic": f"Найдите больший корень уравнения x² − {a * a} = 0.",
        "functions": f"Найдите y по формуле y = {b}x + 3 при x = {a}.",
        "arithmetic": f"Вычислите ({a} + {b}) · 3.",
        "inequalities": f"Найдите наименьшее целое решение неравенства {b}x + 1 ≥ {a * b + 1}.",
    }
    if kind in extended.TOPICS:
        p[kind] = extended.data(kind, n)[0]
    number, title, *_ = TOPICS[kind]
    return dict(
        id=f"{kind}-{n}",
        category=kind,
        index=n,
        number=number,
        topic=title,
        statement=p[kind],
        source="author",
        exam_year=2027,
        source_url=SPEC,
        difficulty="basic",
    )


def solve(t):
    k, n = t["category"], t["index"]
    a, b = n + 2, 2 + n % 7
    x = sp.Symbol("x", real=True)
    # Independent reference calculations use a different path from the display arithmetic.
    unit = "см" if k == "geometry" else ""
    if k in extended.TOPICS:
        _, lines, answer, checks, unit = extended.data(k, n)
    elif k == "equations":
        middle = b * a + a - a
        answer = middle // b
        lines = [
            f"{b}x = {b * a + a} − {a} = {middle}",
            f"x = {middle} / {b} = {answer}",
        ]
        checks = [
            middle + a == b * a + a,
            sp.solve(b * x + a - (a * b + a), x) == [answer],
        ]
    elif k == "probability":
        middle = a + b
        answer = Fraction(a, middle)
        lines = [f"{a} + {b} = {middle}", f"P = {a}/{middle} = {answer}"]
        checks = [middle - a == b, 1 - sp.Rational(b, middle) == answer, 0 < answer < 1]
    elif k == "progressions":
        middle = 5 * b
        answer = a + middle
        lines = [f"(6 − 1) · {b} = {middle}", f"{a} + {middle} = {answer}"]
        checks = [middle == sum([b] * 5), answer == list(accumulate([a] + [b] * 5))[-1]]
    elif k in {"geometry", "roots", "quadratic"}:
        factor = {"geometry": 5, "roots": 2, "quadratic": 1}[k]
        middle = {
            "geometry": (3 * a) ** 2 + (4 * a) ** 2,
            "roots": 2 * a * a * 2,
            "quadratic": a * a,
        }[k]
        answer = factor * a
        lines = [
            {
                "geometry": f"{3 * a}² + {4 * a}² = {middle}",
                "roots": f"√({2 * a * a} · 2) = √{middle}",
                "quadratic": f"x² = {middle}",
            }[k],
            (
                f"x = ±{answer}   ⇒   xₘₐₓ = {answer}"
                if k == "quadratic"
                else f"√{middle} = {answer}"
            ),
        ]
        checks = [middle == answer**2, sp.sqrt(middle) == answer, answer > 0]
    elif k == "fractions":
        middle = 2 * a
        answer = Fraction(3, middle)
        lines = [f"1/{a} = 2/{middle}", f"2/{middle} + 1/{middle} = {answer}"]
        checks = [
            Fraction(1, a) == Fraction(2, middle),
            sp.Rational(1, a) + sp.Rational(1, 2 * a) == answer,
        ]
    elif k == "powers":
        middle = 5 - 3
        answer = a**middle
        lines = [f"5 − 3 = {middle}", f"{a}² = {answer}"]
        checks = [3 + middle == 5, sp.Rational(a**5, a**3) == answer]
    elif k == "functions":
        middle = a * b
        answer = middle + 3
        lines = [f"{b} · {a} = {middle}", f"y = {middle} + 3 = {answer}"]
        checks = [middle // b == a, (b * x + 3).subs(x, a) == answer]
    elif k == "inequalities":
        middle = a * b + 1 - 1
        answer = middle // b
        lines = [f"{b}x ≥ {a * b + 1} − 1 = {middle}", f"x ≥ {answer}"]
        checks = [
            middle + 1 == a * b + 1,
            b * (answer - 1) + 1 < a * b + 1 <= b * answer + 1,
        ]
    else:
        middle = a + b
        answer = 3 * middle
        lines = [f"{a} + {b} = {middle}", f"{middle} · 3 = {answer}"]
        checks = [middle - b == a, 3 * a + 3 * b == answer]
    if not all(checks) or t.get("answer", str(answer)) != str(answer):
        raise ValueError("Проверка решения не прошла")
    return dict(
        answer=str(answer),
        unit=unit,
        steps=[
            dict(
                before=before,
                operation=note,
                result=line,
                explanation=note,
                speech=note,
                animation="reveal",
                restrictions=["Длина положительна"]
                if k == "geometry"
                else ["Знаменатели положительны"]
                if k in {"fractions", "probability"}
                else ["Параметры — положительные целые числа"],
                verified=True,
            )
            for before, note, line in zip(
                [t["statement"], lines[0]], TOPICS[k][2:], lines
            )
        ],
        checks=list(map(bool, checks)),
    )

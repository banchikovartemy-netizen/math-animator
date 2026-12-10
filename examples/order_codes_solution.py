"""Birthday collisions: exact finite combinatorics, not a Monte Carlo estimate."""
from fractions import Fraction
from decimal import Decimal,localcontext
import math
import sympy as sp
from explanation.model import Solution,Step
from math_engine.checks import identity,Check

N=1_000_000
ORDERS=1000


def probability():
    no_repeat=Fraction(1)
    for k in range(ORDERS):
        no_repeat*=Fraction(N-k,N)
    return 1-no_repeat


def build_solution():
    p=probability()
    with localcontext() as context:
        context.prec=50
        evaluated=Decimal(p.numerator)/Decimal(p.denominator)
    symbolic=1-sp.prod(1-sp.Rational(k,N) for k in range(ORDERS))
    stable=-math.expm1(sum(math.log1p(-k/N) for k in range(ORDERS)))
    checks=[identity('Количество шестизначных строк с ведущими нулями',sp.Integer(10)**6,sp.Integer(N)),
            identity('Число неупорядоченных пар заказов',sp.binomial(ORDERS,2),sp.Integer(499500)),
            identity('Точная вероятность: независимая проверка Fraction и SymPy',sp.Rational(p.numerator,p.denominator),symbolic),
            Check('Вероятность лежит строго между 0 и 1','passed' if 0<p<1 else 'failed','Точное сравнение рациональных чисел'),
            Check('Устойчивый численный расчёт совпадает с точным','passed' if abs(stable-float(evaluated))<1e-13 else 'failed','log1p/expm1 против точной дроби с вычислением Decimal(50)',f'P={evaluated}; tolerance=1e-13'),
            Check('Округление до десятых процента: 39,3%','passed' if round(float(evaluated)*100,1)==39.3 else 'failed','Округление точного результата'),
            identity('Вероятность избежать первого занятого кода',sp.Rational(N-1,N),1-sp.Rational(1,N))]
    return Solution('1000 заказов получают независимые случайные коды из 000000–999999. Каков шанс хотя бы одного совпадения?',
      'Вероятность коллизии и практический способ обеспечить уникальность',
      'Комбинаторика: условные вероятности без повторов, правило произведения и дополнение события',
      'Все 10^6 кодов равновероятны, ведущие нули разрешены, назначения независимы, повтор допустим при генерации',[
      Step('У разных заказов может оказаться один код',[],'Два разных заказа с одинаковым кодом: иллюстрация возможного события, не симуляция','FadeIn'),
      Step('Пар для сравнения очень много',[r'\binom{1000}{2}=\frac{1000\cdot999}{2}=499500'],'Показать число пар','Write'),
      Step('При отсутствии предыдущих повторов исключаем k занятых кодов',[r'q=\prod_{k=0}^{999}(1-k/10^6)\approx0.6067',r'P=1-q\approx39.3\%'],'Точная формула и округлённый результат','TransformMatchingTex'),
      Step('При создании реального ID обеспечиваем уникальность',[],'Генератор → атомарное ограничение UNIQUE; при конфликте повторяем генерацию','Create')],checks)

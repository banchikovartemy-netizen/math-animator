from manim import *
from animation.components import ExplainedScene,ACCENT
from examples.order_codes_solution import N,ORDERS


class OrderCodes(ExplainedScene):
    sample=False

    def text(self,value,y=0,size=25,color=WHITE,width=12):
        obj=Text(value,font='DejaVu Sans',font_size=size,color=color)
        self.fit(obj,width=width,height=.6);obj.move_to(UP*y);self.check_frame(obj);return obj

    def eq(self,value,y=0,size=40,color=WHITE):
        obj=MathTex(value,font_size=size,color=color)
        self.fit(obj,width=12,height=1.2);obj.move_to(UP*y);self.check_frame(obj);return obj

    def construct(self):
        title=self.heading('Миллион кодов — и всё равно совпадения?')
        counts=self.text('1000 заказов • 1 000 000 кодов',2.35,size=29)
        condition=self.text('Коды 000000–999999: независимый равновероятный выбор.',-3.35,size=23)
        self.play(Write(counts),FadeIn(condition),run_time=.7)
        sample_label=self.text('Пример возможного совпадения',1.35,size=23)
        cards=VGroup()
        code_objects=[]
        for order,x in [(17,-2.8),(842,2.8)]:
            box=RoundedRectangle(width=3.5,height=1.35,corner_radius=.1,color=BLUE).move_to([x,.2,0])
            label=self.text(f'Заказ №{order}',size=23).move_to([x,.55,0])
            code=self.text('314159',size=36,color=YELLOW).move_to([x,-.05,0])
            cards.add(VGroup(box,label,code));code_objects.append(code)
        duplicate=self.text('Разные заказы — одинаковый код',-1.2,size=28,color=RED)
        self.check_frame(cards)
        self.play(FadeIn(cards),FadeIn(sample_label),run_time=.7)
        highlights=VGroup(*[SurroundingRectangle(code,color=RED,buff=.1) for code in code_objects])
        self.play(Create(highlights),FadeIn(duplicate),run_time=.7);self.wait(3)
        self.play(FadeOut(cards),FadeOut(sample_label),FadeOut(highlights),FadeOut(duplicate),run_time=.5)
        pairs=self.eq(r'\binom{1000}{2}=\frac{1000\cdot999}{2}=499500',.8)
        why=self.text('Почти полмиллиона пар для сравнения!',-.7,size=29,color=YELLOW)
        self.play(Write(pairs),FadeIn(why),run_time=.9);self.wait(3)
        self.play(FadeOut(pairs),FadeOut(why),run_time=.4)
        q=self.eq(r'q=\prod_{k=0}^{999}\left(1-\frac{k}{10^6}\right)\approx0{,}6067',.9,size=39)
        q_label=self.text('q — вероятность без повторов',1.8,size=23)
        explanation=self.text('Если k кодов уже различны, следующий подходит с шансом 1 − k/10⁶.',-.45,size=23)
        result=self.eq(r'P=1-q\approx39{,}3\%',-1.6,size=52,color=ACCENT)
        self.play(Write(q),FadeIn(q_label),FadeIn(explanation),run_time=1)
        self.wait(2)
        self.play(Write(result),run_time=.8);self.wait(4)
        self.play(FadeOut(q),FadeOut(q_label),FadeOut(explanation),result.animate.move_to(UP*1.1),run_time=.6)
        advice=self.text('Случайность не гарантирует уникальность.',2.35,size=28)
        before=self.text('До проверки уникальности',1.8,size=22)
        self.play(ReplacementTransform(counts,advice),FadeIn(before),run_time=.5)
        boxes=VGroup(*[RoundedRectangle(width=3.5,height=1,corner_radius=.1,color=ManimColor(ACCENT)).move_to([x,-.3,0]) for x in [-3,3]])
        labels=VGroup(self.text('Генератор',size=25).move_to([-3,-.3,0]),self.text('UNIQUE в базе',size=25).move_to([3,-.3,0]))
        forward=Arrow([-1.2,-.3,0],[1.2,-.3,0],buff=.05,color=ManimColor(ACCENT))
        loop=VGroup(Line([3,-.8,0],[3,-1.6,0]),Line([3,-1.6,0],[-3,-1.6,0]),Arrow([-3,-1.6,0],[-3,-.8,0],buff=.03))
        retry=self.text('Конфликт? Генерируем новый код.',-2.1,size=24)
        final=self.text('Уникальность обеспечивает ограничение в базе и повтор при конфликте.',-3.35,size=22)
        self.check_frame(boxes,labels,forward,loop,retry,final)
        self.play(Create(boxes),FadeIn(labels),Create(forward),run_time=.8)
        self.play(Create(loop),FadeIn(retry),ReplacementTransform(condition,final),run_time=.8)
        self.wait(2 if self.sample else 5)


class OrderCodesSample(OrderCodes):
    sample=True

from fractions import Fraction
from examples.order_codes_solution import N,ORDERS,probability,build_solution


def test_exact_collision_probability_and_rounding():
    p=probability()
    assert isinstance(p,Fraction)
    assert abs(float(p)-0.39326702855852065)<1e-15
    assert round(100*float(p),1)==39.3
    assert ORDERS==1000 and N==10**6
    assert all(check.status=='passed' for check in build_solution().checks)


def test_reference_small_example():
    # Two draws from ten equally likely codes collide with probability 1/10.
    q=Fraction(1)
    for k in range(2):q*=Fraction(10-k,10)
    assert 1-q==Fraction(1,10)
    # It is a probability of any collision, not the expected number of matching pairs.
    assert probability()!=Fraction(ORDERS*(ORDERS-1),2*N)

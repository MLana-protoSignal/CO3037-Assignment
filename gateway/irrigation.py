"""DOCX irrigation formula; round down to whole seconds for actuator safety."""
from decimal import Decimal, ROUND_FLOOR
from gateway.protocol import number
FIELDS = {'area_dm2': (0.01, 100000), 'depth_dm': (0.01, 100), 'flow_rate_lps': (0.0001, 1000), 'coefficient': (0, 0.2)}
def validate_formula(value):
    if not isinstance(value, dict) or set(value) != set(FIELDS): raise ValueError('invalid irrigation formula fields')
    return {k: number(value[k], *bounds) for k, bounds in FIELDS.items()}
def calculate(probability, formula):
    p = Decimal(str(number(probability, 0, 1)))
    f = {k: Decimal(str(v)) for k, v in validate_formula(formula).items()}
    volume = f['area_dm2'] * f['depth_dm'] * max(Decimal(0), p-Decimal('0.5')) * f['coefficient']
    seconds = volume / f['flow_rate_lps']
    return float(volume), float(seconds), int(seconds.to_integral_value(rounding=ROUND_FLOOR))

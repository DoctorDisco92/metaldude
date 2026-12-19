"""Parameter indices shared by the skin generator and the tests. Parsed from the
Param enum in src/metalguy.cpp so they can never drift apart."""
import os, re
_src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src', 'metalguy.cpp')).read()
_enum = _src[_src.index('enum Param'):]
_enum = _enum[_enum.index('{') + 1:_enum.index('}')]
_enum = re.sub(r'//[^\n]*', '', _enum)
_names = [n.strip() for n in _enum.split(',') if n.strip()]
P = {n[2:]: i for i, n in enumerate(_names) if n != 'P_COUNT'}
COUNT = _names.index('P_COUNT')
CHANNELS = ['REV', 'NU', 'FRIED', 'CLEAN']

import easy_scpi as scpi
from pyvisa.constants import Parity, StopBits

psu = scpi.Instrument(
    port='COM37',
    baud_rate=38400,
    data_bits=8,
    parity=Parity.none,
    stop_bits=StopBits.one,
    read_termination='\n',
    write_termination='\n',
    timeout=5000,
)
psu.connect()
print(psu.query('*IDN?'))
psu.disconnect()
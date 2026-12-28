# MicroPython CAN Bus Library

MicroPython library for MCP2515, it works for most of the MicroPython boards.
This version of the library is extended to optimize for speed and to use
static memory where practical. CAN operations must be deferred out of hard IRQ handlers.

With this library, you can,

- Send a CAN 2.0 frame
- Receive a CAN 2.0 frame (as a new buffer or into a pre-allocated buffer)
- Get data from OBD-II
- Configure two acceptance masks and six filters.
- Decode various error registers into human-readable form.

## Getting Started

This MCP2515 library could be used for any MCU or platform supported by Micropython, such as Pyboard, ESP32, ESP8286, RP2040 etc.

### Wiring

If you are using a MCP2515 module with a MicroPython board, you can connect the SPI interface of your MicroPython board with MCP2515.

If you want to use an existing dev board with integrated CAN BUS support, please try:
- [CANBed RP2040](https://www.longan-labs.cc/1030014.html)

### Library installation

1. [Download the source ZIP](https://github.com/Longan-Labs/MicroPython_CAN_BUS_MCP2515/archive/refs/heads/master.zip) and extract it on your computer.
2. In Thonny, select the MicroPython interpreter for the board. Open the Files pane and upload the entire `canbus` folder to the board's root directory. Keep the `internal` subdirectory and all `__init__.py` files.
3. Restart the interpreter and try `from canbus import Can, CanMsg` in the board's REPL.

The board should contain `/canbus/__init__.py` and `/canbus/CAN.py`. Copying only `CAN.py` leaves out the SPI and MCP2515 modules. You can use this method even if the package is missing from the package manager.

### Example
```
'''
A simple exmaple to send data to can bus
'''

import sys
import time

from canbus import Can, CanError, CanMsg, CanMsgFlag

# setup
can = Can()

# initilize
ret = can.begin()
if ret != CanError.ERROR_OK:
    print("Error to initilize can!")
    sys.exit(1)
print("initlized succesufully!")

# send
while True:
    data = b"\x12\x34\x56\x78\x9A\xBC\xDE\xF0"
    
    # standard format frame message
    msg = CanMsg(can_id=0x123, data=data)
    error = can.send(msg)
    if error == CanError.ERROR_OK:
        print('1------------------------------')
            
    # extended format frame message
    msg = CanMsg(can_id=0x12345678, data=data, flags=CanMsgFlag.EFF)
    error = can.send(msg)
    if error == CanError.ERROR_OK:
        print('2------------------------------')

    time.sleep(1)
```

For more details of the Library API, please read docs/api.md for details.

# Contact us

Welcome to report issues to us.

If you have any other question, please feel free to contact support@longan-labs.cc



## Regression tests

Run `python -m unittest discover -s tests -v` with CPython from the repository root. These tests use a mocked SPI/register interface and do not replace tests on actual MCP2515 hardware.

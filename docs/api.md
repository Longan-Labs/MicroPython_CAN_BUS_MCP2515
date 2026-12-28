# Library import
```python
from canbus import Can, CanError, CanMsg, CanMsgFlag
```

# API List

## Main functional classes

### Can class

- Can()

  Create a can bus instance and return it.

  Example:
  ```python
  can = Can()
  ```

- can.begin()

  Initialize the can bus and return a CanError value.

  Example:
  ```python
  error = can.begin()
  if error != CanError.ERROR_OK:
      print("Failed to initialize can!")
  ```

- can.checkReceive()

  Check if there is any message available and return True/False.

- can.recv()

  Read a message from the can bus and return a CanError value and a CanMsg object.

  Example:
  ```python
  if can.checkReceive():
      error, msg = can.recv()
      if error == CanError.ERROR_OK:
          print("Can id", msg.can_id)
          print("Can data", msg.data)
  ```

- can.recvinto()

  Read a message from the can bus into an existing message buffer and return a CanError value.  Note: `recvinto()` is not supported for hard IRQs.  The interrupt handler should defer calling `recvinto()` until interrupt processing is safe.  The buffer must be writable (for example, `bytearray(8)`); only its first `msg.dlc` bytes are valid. If it is too short, `CanError.ERROR_SHORTBUF` is returned and the pending frame is retained for a retry.

  Example:
  ```python
  msg = CanMsg(0,bytearray(8))
  if can.checkReceive():
      error = can.recvinto(msg)
      if error == CanError.ERROR_OK:
          print("Can id", msg.can_id)
          print("Can data", msg.data)
  ```

- can.send(msg)

  Write a message to the can bus and return a CanError value.

  Example:
  ```python
  msg = CanMsg(can_id=0x123, data=b"\x12\x34\x56\x78\x9A\xBC\xDE\xF0")
  error = can.send(msg)
  if error != CanError.ERROR_OK:
      print("Failed to send!")
  ```

- can.getStatus()

  Get value of MCP2515 CANSTAT status register.  Can be decoded and printed by
  using CanError.decode()

  Example:
  ```python
  stat = can.getStatus()
  print(CanError.decode(status=stat))
  ```

- can.getInterrupts()

  Get value of MCP2515 CANINTF interrupt register.  Can be decoded and printed
  by using CanError.decode()

  Example:
  ```python
  intr = can.getInterrupts()
  print(CanError.decode(interrupt=intr))
  ```

- can.clearInterrupts()

  Clear MCP2515 interrupt register.  Clears any pending interrupt flags, including unread RX frame flags. Do not call this before reading frames you want to retain.

  Example:
  ```python
  intr = can.getInterrupts()
  can.clearInterrupts()
  print(CanError.decode(interrupt=intr))
  ```

### CanMsg class

- CanMsg()

  Create a can bus message to send to the can bus.

  Example:
  ```python
  data = b"\x12\x34\x56\x78\x9A\xBC\xDE\xF0"
  
  # Send a standard format frame message
  msg = CanMsg(can_id=0x123, data=data)
  can.send(msg)

  # Send an extended format frame message
  msg = CanMsg(can_id=0x12345678, data=data, flags=CanMsgFlag.EFF)
  can.send(msg)

  # Send a remote transmission request frame (usually no data) with extended id
  msg = CanMsg(can_id=0x12345678, flags=CanMsgFlag.EFF | CanMsgFlag.RTR )
  can.send(msg)
  ```

- Attributes

  When receiving a frame, we can get the message details from the following attributes:

    - can_id: the 11-bit or 29-bit can id
    - is_remote_frame: whether it is a remote transmission request message
    - is_extended_id: whether it is an extended format frame message
    - data: the message data
    - dlc: the length of the message data

    Example:
    ```python
    if can.checkReceive():
        error, msg = can.recv()
        if error == CanError.ERROR_OK:
            print("Can id", msg.can_id)
            print("Is rtr frame", msg.is_remote_frame)
            print("Is eff frame", msg.is_extended_id)
            print("Can data", msg.data)
            print("Can data dlc", msg.dlc)
    ```

## Utility classes

### CanMsgFlag class

The possible values are:

- CanMsgFlag.RTR
- CanMsgFlag.EFF

These flags indicate whether a message is a remote transmission request or an extended format frame.

### CanError class

Many functions will return a CanError value. The possible values are:

- CanError.ERROR_OK
- CanError.ERROR_FAIL
- ...

Note: any value other than CanError.ERROR_OK means an actual error.

#### CanError.decode(status=None,interrupt=None,error=None,txctl=None)

Return a string decoding the output from getStatus(), getInterrupt(), the
MCP2515 EFLG error register, or the MCP2515 TXBnCTRL registers.  Use only
keyword arguments: any or all of them may be given, and each of those supplied
will be decoded. 

## advanced usages

### loopback mode

- can.setLoopback()

  Sets loopback mode in the MCP2515 for testing without an attached CAN bus.
  Packets sent immediately show up as input.

### filters & masks

- init masks

  set the mask register of MCP2515, the function declaration is as below:

  ```
  error = init_mask(self, mask, is_ext_id, mask_can_id)
  ```

  arguments:

    - mask: which register to set, values can only be 0 or 1
    - is_ext_id: whether it is set for extended format frame id or standard format frame id.
    - mask_can_id: 11 bit or 29 bit can id mask accordingly

  The function will return a CanError value.

  Example:
  ```python
  error = can.init_mask(0, False, 0x3FF)
  error = can.init_mask(1, True, 0x1FFFFFFF)
  ```

- init filters

  set the filter register of MCP2515, the function declaration is as below:

  ```
  error = init_filter(self, filter, is_ext_id, filter_can_id)
  ```

  arguments:

    - filter: which register to set, values can be from 0 to 5.
    - is_ext_id: whether it is set for extended format frame id or standard format frame id.
    - filter_can_id: 11 bit or 29 bit can id filter accordingly

  The function will return a CanError value.

  Example:
  ```python
  error = can.init_filter(0, False, 0x123)
  error = can.init_filter(1, True, 0x12345678)
  ```

- Notes

  there are 2 masks and 6 filters on MCP2515.

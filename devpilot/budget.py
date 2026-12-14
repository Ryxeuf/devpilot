"""Host-selected bounded inference reservation; never accepted from issue content."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Budget:
    calls: int=8
    tokens: int=8192
    seconds: int=600

    def __post_init__(self):
        if any(type(x) is not int for x in (self.calls,self.tokens,self.seconds)):
            raise ValueError("budget values must be integers")
        if not (1<=self.calls<=32 and 1024<=self.tokens<=32768 and 30<=self.seconds<=1200):
            raise ValueError("budget outside approved bounds")
        if self.tokens%1024 or self.calls*1024>self.tokens:
            raise ValueError("budget must cover 1024 reserved tokens per call")

"""Host-selected bounded inference reservation; never accepted from issue content."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Budget:
    calls: int=8
    tokens: int=8192
    seconds: int=600
    output: int=1024
    context: int=32768

    @classmethod
    def from_policy(cls, data):
        if not isinstance(data, dict) or set(data) != {"calls","tokens","seconds","output","context"}:
            raise ValueError("invalid inference policy")
        return cls(**data)

    def __post_init__(self):
        if any(type(x) is not int for x in (self.calls,self.tokens,self.seconds,self.output,self.context)):
            raise ValueError("budget values must be integers")
        if not (1<=self.calls<=32 and 1024<=self.tokens<=32768 and 30<=self.seconds<=1200):
            raise ValueError("budget outside approved bounds")
        if self.output not in (1024,2048,4096) or self.context != 32768:
            raise ValueError("unsupported inference limits")
        if self.tokens%1024 or self.calls*self.output>self.tokens:
            raise ValueError("budget must cover all calls at the selected output limit")

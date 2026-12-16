from dataclasses import dataclass, field


@dataclass
class AppError(Exception):
    code: str
    message: str
    status_code: int
    details: list[dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__(self.message)

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Protocol

from glue.core import Sprite
from glue.formats import formats

if TYPE_CHECKING:
    class Manager(Protocol):
        def process(self) -> None: ...
else:
    class Manager: ...

class BaseManager(ABC):

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.config = kwargs
        self.sprites: list[Sprite] = []

    def process(self) -> None:
        self.find_sprites()
        self.validate()
        self.save()

    def add_sprite(self, path: str) -> None:
        """Create a new Sprite using this path and name and append it to the
        sprites list.

        :param path: Sprite path.
        :param name: Sprite name.
        """
        sprite = Sprite(path=path, config=self.config)
        self.sprites.append(sprite)

    @abstractmethod
    def find_sprites(self) -> None:
        ...

    def validate(self) -> None:
        """Validate all sprites inside this manager."""

        for sprite in self.sprites:
            sprite.validate()

    def save(self) -> None:
        """Save all sprites inside this manager."""

        for format_name in self.config['enabled_formats']:
            format_cls = formats[format_name]
            for sprite in self.sprites:
                format = format_cls(sprite=sprite)
                format.validate()
                if format.needs_rebuild() or sprite.config['force']:
                    print(f"Format '{format_name}' for sprite '{sprite.name}' needs rebuild...")
                    format.build()
                else:
                    print(f"Format '{format_name}'' for sprite '{sprite.name}' already exists...")

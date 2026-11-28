from ..core import Sprite


class HorizontalAlgorithm:

    def process(self, sprite: Sprite) -> None:
        x = 0
        for image in sprite.images:
            image.y = 0
            image.x = x
            x += image.absolute_width

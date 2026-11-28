from ..core import Sprite


class VerticalAlgorithm:

    def process(self, sprite: Sprite) -> None:
        y = 0
        for image in sprite.images:
            image.x = 0
            image.y = y
            y += image.absolute_height

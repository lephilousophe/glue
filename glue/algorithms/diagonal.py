from ..core import Sprite


class DiagonalAlgorithm:

    def process(self, sprite: Sprite) -> None:
        x = y = 0
        for image in sprite.images:
            image.x = x
            image.y = y
            x += image.absolute_width
            y += image.absolute_height

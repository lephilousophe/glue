from ..core import Sprite


class VerticalRightAlgorithm:

    def process(self, sprite: Sprite) -> None:
        max_width = max(i.width for i in sprite.images)
        y = 0
        for image in sprite.images:
            image.x = max_width - image.width
            image.y = y
            y += image.absolute_height

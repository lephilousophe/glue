from __future__ import annotations

import configparser
import copy
import hashlib
import io
import os
import re
from functools import cached_property
from typing import TYPE_CHECKING, Any, Protocol, cast

from PIL import Image as PILImage

from glue.exceptions import PILError, SourceImagesNotFoundError
from glue.formats import ImageFormat
from glue.helpers import round_up

if TYPE_CHECKING:
    class HasConfigPath(Protocol):
        @property
        def config_path(self) -> str: ...
else:
    class HasConfigPath: ...

class ConfigurableFromFile:
    def _get_config_from_file(self: HasConfigPath, filename: str, section: str) -> dict[str, bool|str]:
        """Return, as a dictionary, all the available configuration inside the
        sprite configuration file on this sprite path."""

        def clean(value: str) -> bool|str:
            return {'true': True, 'false': False}.get(value.lower(), value)

        config = configparser.RawConfigParser()
        config.read(os.path.join(self.config_path, filename))
        try:
            keys = config.options(section)
        except configparser.NoSectionError:
            return {}
        return {k: clean(config.get(section, k)) for k in keys}


class Image(ConfigurableFromFile):

    def __init__(self, path: str, config: dict[str, Any]):
        self.path = path
        self.filename = os.path.basename(path)
        self.dirname = self.config_path = os.path.dirname(path)

        self.config = copy.deepcopy(config)
        self.config.update(self._get_config_from_file('sprite.conf', self.filename))

        self.x: int | None = None
        self.y: int | None = None
        self.original_width = self.original_height = 0

        with open(self.path, "rb") as img:
            self._image_data = img.read()

        print(f"\t{self.filename} added to sprite")

    @cached_property
    def image(self) -> PILImage.Image:
        """Return a Pil representation of this image """

        imageio = io.BytesIO(self._image_data)

        try:
            source_image = PILImage.open(imageio)
            img = PILImage.new('RGBA', source_image.size, (0, 0, 0, 0))

            if source_image.mode == 'L':
                alpha = source_image.split()[0]
                transparency = source_image.info.get('transparency')
                mask = PILImage.eval(alpha, lambda a: 0 if a == transparency else 255)
                img.paste(source_image, (0, 0), mask=mask)
            else:
                img.paste(source_image, (0, 0))
        except OSError as e:
            raise PILError(str(e)) from e
        finally:
            imageio.close()

        self.original_width, self.original_height = img.size

        # Crop the image searching for the smallest possible bounding box
        # without losing any non-transparent pixel.
        # This crop is only used if the crop flag is set in the config.
        if self.config['crop']:
            img = img.crop(img.split()[-1].getbbox())
        return img

    @property
    def width(self) -> int:
        """Return Image width"""
        return self.image.size[0]

    @property
    def height(self) -> int:
        """Return Image height"""
        return self.image.size[1]

    @property
    def padding(self) -> tuple[int, int, int, int]:
        """Return a 4-elements list with the desired padding."""
        return self._generate_spacing_info(self.config['padding'])

    @property
    def margin(self) -> tuple[int, int, int, int]:
        """Return a 4-elements list with the desired marging."""
        return self._generate_spacing_info(self.config['margin'])

    def _generate_spacing_info(self, data: str) -> tuple[int, int, int, int]:

        data_: list[str] = data.split(',' if ',' in data else ' ')

        if len(data_) == 4:
            pass
        elif len(data_) == 3:
            data_ = [*data_, data_[1]]
        elif len(data_) == 2:
            data_ = data_ * 2
        elif len(data) == 1:
            data_ = data_ * 4
        else:
            data_ = ['0'] * 4

        ret = tuple(int(d) for d in data_)
        assert len(ret) == 4
        return ret

    @cached_property
    def horizontal_spacing(self) -> int:
        """Return the horizontal padding and margin for this image."""
        return self.padding[1] + self.padding[3] + self.margin[1] + self.margin[3]

    @cached_property
    def vertical_spacing(self) -> int:
        """Return the vertical padding and margin for this image."""
        return self.padding[0] + self.padding[2] + self.margin[0] + self.margin[2]

    @property
    def absolute_width(self) -> int:
        """Return the total width of the image taking count of the margin,
        padding and ratio."""
        return round_up(self.width + self.horizontal_spacing * max(self.config['ratios']))

    @property
    def absolute_height(self) -> int:
        """Return the total height of the image taking count of the margin,
        padding and ratio.
        """
        return round_up(self.height + self.vertical_spacing * max(self.config['ratios']))

    def __lt__(self, img: Image) -> bool:
        """Use maxside, width, height or area as ordering algorithm.

        :param img: Another :class:`~Image`."""
        ordering = self.config['algorithm_ordering']
        ordering = ordering.removeprefix('-')

        # square algorithm needs a sorting based on size
        if ordering == "filename" and self.config['algorithm'] != 'square':
            return self.filename > img.filename
        if ordering == 'width':
            return self.absolute_width <= img.absolute_width
        if ordering == 'height':
            return self.absolute_height <= img.absolute_height
        if ordering == 'area':
            return self.absolute_width * self.absolute_height <= img.absolute_width * img.absolute_height
        return max(self.absolute_width, self.absolute_height) <= max(img.absolute_width, img.absolute_height)


class Sprite(ConfigurableFromFile):

    config_filename = 'sprite.conf'
    config_section = 'sprite'
    valid_extensions = ('png', 'jpg', 'jpeg', 'gif')

    def __init__(self, path: str, config: dict[str, Any], name: str | None=None) -> None:
        self.path = self.config_path = path
        self.config = copy.deepcopy(config)
        self.config.update(self._get_config_from_file('sprite.conf', 'sprite'))
        self.name = name or self.config.get('name', os.path.basename(path))

        # Setup ratios
        ratios = self.config['ratios'].split(',')
        ratios = {float(rs) for r in ratios if (rs := r.strip())}

        # Always add 1.0 as a required ratio
        ratios.add(1.0)

        # Create a sorted list of ratios
        self.ratios = sorted(ratios)
        self.max_ratio = max(self.ratios)
        self.config['ratios'] = self.ratios

        # Discover images inside this sprite
        self.images = self._locate_images()

        img_format = ImageFormat(sprite=self)
        for ratio in ratios:
            ratio_output_key = f'ratio_{ratio}_output'
            if ratio_output_key not in self.config:
                self.config[ratio_output_key] = img_format.output_path(ratio)

        print(f"Processing '{self.name}':")

        # Generate sprite map
        self.process()

    def process(self) -> None:
        algorithm_cls = algorithms[self.config['algorithm']]
        algorithm = algorithm_cls()
        algorithm.process(self)

    def validate(self) -> None:
        pass

    @cached_property
    def hash(self) -> str:
        """ Return a hash of this sprite. In order to detect any change on
        the source images  it use the data, order and path of each image.
        In the same way it use this sprite settings as part of the hash.
        """
        hash_list: list[bytes] = []
        for image in self.images:
            hash_list.extend((os.path.relpath(image.path).encode('utf-8'), image._image_data))

        for key, value in self.config.items():
            hash_list.extend((key.encode('utf-8'), str(value).encode('utf-8')))

        return hashlib.sha1(b''.join(hash_list)).hexdigest()[:10] # ruff: ignore [hashlib-insecure-hash-function]

    @cached_property
    def canvas_size(self) -> tuple[int, int]:
        """Return the width and height for this sprite canvas"""
        width = height = 0
        for image in self.images:
            assert(image.x is not None and image.y is not None)
            x = image.x + image.absolute_width
            y = image.y + image.absolute_height
            width  = max(width, x)
            height = max(height, y)
        return round_up(width), round_up(height)

    def sprite_path(self, ratio: float=1.0) -> str:
        return cast(str, self.config[f'ratio_{ratio}_output'])

    def _locate_images(self) -> list[Image]:
        """Return all valid images within a folder.

        All files with a extension not included in
        (png, jpg, jpeg and gif) or beginning with '.' will be ignored.

        If the folder doesn't contain any valid image it will raise
        :class:`~SourceImagesNotFoundError`

        The list of images will be ordered using the desired ordering
        algorithm. The default is 'maxside'.
        """
        extensions = '|'.join(self.valid_extensions)
        extension_re = re.compile(rf'.+\.({extensions})$', re.IGNORECASE)
        files = sorted(os.listdir(self.path))

        images = []
        for root, _dirs, files in os.walk(self.path, followlinks=self.config['follow_links']):
            for filename in sorted(files):
                if not filename.startswith('.') and extension_re.match(filename):
                    images.append(Image(path=os.path.join(root, filename), config=self.config))
            if not self.config['recursive']:
                break

        if not images:
            raise SourceImagesNotFoundError(self.path)

        images = sorted(images, reverse=self.config['algorithm_ordering'][0] != '-')

        return images

from glue.algorithms import algorithms

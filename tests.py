from __future__ import annotations

import json
import logging
import os
import plistlib
import shutil
import sys
import unittest
from collections.abc import Generator, Iterable
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
from typing import Literal, cast, overload
from unittest.mock import Mock, patch

import css_parser
from PIL import Image as PILImage

from glue.bin import main
from glue.core import Image

# Fix argparse messages on Windows
sys.modules['__main__'].__spec__ = None

RED = (255, 0, 0, 255)
CYAN = (0, 255, 255, 255)
PINK = (255, 0, 255, 255)
BLUE = (0, 0, 255, 255)
GREEN = (0, 255, 0, 255)
YELLOW = (255, 255, 0, 255)
BLACK = (0, 0, 0, 255)
GREY = (128, 128, 128, 255)
WHITE = (255, 255, 255, 255)
TRANSPARENT = (0, 0, 0, 0)

COLORS = {RED: 'RED',
          CYAN: 'CYAN',
          PINK: 'PINK',
          BLUE: 'BLUE',
          GREEN: 'GREEN',
          YELLOW: 'YELLOW',
          BLACK: 'BLACK',
          GREY: 'GREY',
          WHITE: 'WHITE',
          TRANSPARENT: 'TRANSPARENT'}


class TestGlue(unittest.TestCase):

    TEST_PATH = 'tests_tmp/'

    def setUp(self) -> None:
        css_parser.log.setLevel(logging.ERROR)
        self.base_path = os.path.dirname(os.path.abspath(__file__))
        self.output_path = os.path.join(self.base_path, self.TEST_PATH)
        shutil.rmtree(self.output_path, True)
        os.makedirs(self.output_path)
        self.pwd = os.getcwd()
        os.chdir(self.output_path)
        self.stderr = None
        if sys.stderr == sys.__stderr__: # pragma: no cover
            sys.stderr = self.stderr = StringIO()
        self.stdout = None
        if sys.stdout == sys.__stdout__: # pragma: no cover
            sys.stdout = self.stdout = StringIO()

    def tearDown(self) -> None:
        if sys.stdout == self.stdout: # pragma: no cover
            sys.stdout = sys.__stdout__
            self.stdout = None
        if sys.stderr == self.stderr: # pragma: no cover
            sys.stderr = sys.__stderr__
            self.stderr = None
        os.chdir(self.pwd)
        shutil.rmtree(self.output_path, True)

    def _exists(self, path: str) -> bool:
        return os.path.exists(path)

    def assertExists(self, path: str) -> None:
        assert self._exists(path), f"{path} doesn't exists"

    def assertDoesNotExists(self, path: str) -> None:
        assert not self._exists(path), f"{path} exists"

    def assertColor(self, path: str, color: tuple[int, int, int, int], points: Iterable[tuple[int, int]], tolerance: float=0) -> None:
        with PILImage.open(path) as image:
            for point in points:
                image_color = cast(tuple[int, int, int, int], image.getpixel(point))
                if tolerance:
                    diffs = [abs(x - y) for x, y in zip(color, image_color)]
                    match = max(diffs) < 255 / tolerance
                else:
                    match = image_color == color

                assert match, f"{path} {point} should be {COLORS.get(color, color)} but is {COLORS.get(image_color, image_color)}"

    def assertCSS(self, path: str, class_name: str, properties: dict[str, str], ratio: int | None=None) -> None:
        stylesheet = css_parser.parseFile(path, validate=False)

        file_properties = {}
        for rule in stylesheet.cssRules:
            if isinstance(rule, css_parser.css.CSSStyleRule):
                if class_name in [c.selectorText for c in rule.selectorList]:
                    for declaration in rule.style.getProperties():
                        file_properties[declaration.name] = declaration.value
            elif isinstance(rule, css_parser.css.CSSMediaRule) and (
                ratio and f'min-resolution: {ratio}' in rule.media.mediaText):
                    for media_rule in rule.cssRules:
                        if class_name in [c.selectorText for c in media_rule.selectorList]:
                            for declaration in media_rule.style.getProperties():
                                file_properties[declaration.name] = declaration.value
        assert file_properties == properties

    def create_image(self, path: str, color: tuple[int, int, int, int]=RED, size: tuple[int, int]=(64, 64), margin: int=0, margin_color: tuple[int, int, int, int]=TRANSPARENT) -> str:
        dirname = os.path.dirname(path)
        if not os.path.isdir(dirname):
            os.makedirs(dirname)
        image = PILImage.new('RGB', size, color)
        if margin:
            background = PILImage.new('RGBA', [x + margin for x in size], margin_color)
            background.paste(image, (margin // 2, margin // 2))
            background.save(path)
        else:
            image.save(path)
        return os.path.abspath(path)

    @overload
    def call(self, options: str, capture: Literal[False] = False) -> int: ...

    @overload
    def call(self, options: str, capture: Literal[True]) -> tuple[int, str]: ...

    def call(self, options: str, capture: bool=False) -> int | tuple[int, str]:
        argv = options.split()
        with (redirect_stdout(StringIO()) as out,
              patch.object(sys, 'argv', argv)):
            code = main()
        output = out.getvalue()
        out.close()
        if capture:
            return code, output
        return code

    @contextmanager
    def assertParserError(self, msg: str) -> Generator[None]:
        with (self.assertRaises(SystemExit) as cm,
              redirect_stderr(StringIO()) as err):
            yield
        exc = cm.exception
        assert exc.code == 2
        error = err.getvalue()
        err.close()
        assert msg in error.split('\n')

    def test_bad_args(self) -> None:
        with self.assertParserError("glue: error: You must provide the folder containing the sprites using the first positional argument or --source."):
            self.call("glue")

        with self.assertParserError("glue: error: Directory not found: 'simple'"):
            self.call("glue simple output")

        with self.assertParserError("glue: error: --debug argument is deprecated since v0.3"):
            self.call("glue --debug")

        os.mkdir('simple')
        with self.assertParserError("glue: error: img output required. Please specify an output for img using --output, the second positional argument or --img=<DIR>"):
            self.call("glue simple")
        with self.assertParserError("glue: error: Output required. Please specify an output for the sprite image using --output, the second positional argument or --img=<DIR>"):
            self.call("glue simple --img=")

    def test_simple(self) -> None:
        os.mkdir('simple')
        code = self.call("glue simple output")
        assert code == 4

        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        # Rebuild in order to test the ``needs_rebuild`` method
        code, output = self.call("glue simple output", True)
        assert code == 0
        for format_name in ('img', 'css'):
            assert f"\nFormat '{format_name}' for sprite 'simple' already exists...\n" in output

    def test_source(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue --source=simple output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_output(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple --output=output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_quiet(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code, out = self.call("glue simple output --quiet", capture=True)
        assert code == 0
        assert out == ""

    def test_recursive(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        self.create_image("simple/sub/green.png", GREEN)
        code = self.call("glue simple output --recursive")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", GREEN, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((64, 0), (127, 63)))
        self.assertColor("output/simple.png", BLUE, ((0, 64), (63, 127)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 -64px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-green',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

    def test_project(self) -> None:
        # Empty project
        os.mkdir("sprites")
        code = self.call("glue sprites output --project")
        assert code == 5

        self.create_image("sprites/icons/red.png", RED)
        self.create_image("sprites/icons/blue.png", BLUE)
        self.create_image("sprites/menu/green.png", GREEN)
        self.create_image("sprites/menu/yellow.png", YELLOW)
        self.create_image("sprites/.ignore/pink.png", PINK)
        code = self.call("glue sprites output --project")
        assert code == 0

        self.assertExists("output/icons.png")
        self.assertExists("output/icons.css")
        self.assertExists("output/menu.png")
        self.assertExists("output/menu.css")
        self.assertDoesNotExists("output/ignore.png")
        self.assertDoesNotExists("output/ignore.css")

        self.assertColor("output/icons.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/icons.png", BLUE, ((64, 0), (127, 63)))
        self.assertColor("output/menu.png", YELLOW, ((0, 0), (63, 63)))
        self.assertColor("output/menu.png", GREEN, ((64, 0), (127, 63)))

        self.assertCSS("output/icons.css", '.sprite-icons-red',
                       {'background-image': "url(icons.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/icons.css", '.sprite-icons-blue',
                       {'background-image': "url(icons.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/menu.css", '.sprite-menu-yellow',
                       {'background-image': "url(menu.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/menu.css", '.sprite-menu-green',
                       {'background-image': "url(menu.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_project_config_file(self) -> None:

        os.mkdir("sprites")

        with open('sprites/sprite.conf', 'w') as f:
            f.write("[sprite]\ncss_dir=css\n")

        self.create_image("sprites/icons/red.png", RED)
        self.create_image("sprites/icons/blue.png", BLUE)
        self.create_image("sprites/menu/green.png", GREEN)
        self.create_image("sprites/menu/yellow.png", YELLOW)
        self.create_image("sprites/.ignore/pink.png", PINK)
        code = self.call("glue sprites output --project")
        assert code == 0

        self.assertExists("output/icons.png")
        self.assertExists("css/icons.css")
        self.assertExists("output/menu.png")
        self.assertExists("css/menu.css")
        self.assertDoesNotExists("output/ignore.png")
        self.assertDoesNotExists("output/ignore.css")
        self.assertDoesNotExists("css/ignore.css")

    def test_algorithm_square(self) -> None:
        # should grow right
        self.create_image("simple/red.png", RED, (16, 32))
        self.create_image("simple/blue.png", BLUE, (16, 16))
        code = self.call("glue simple output --algorithm=square")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (15, 31)))
        self.assertColor("output/simple.png", BLUE, ((16, 0), (31, 15)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '16px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-16px 0',
                        'width': '16px',
                        'height': '16px'})

        # should grow down
        self.create_image("simple/red.png", RED, (32, 16))
        self.create_image("simple/blue.png", BLUE, (16, 16))
        code = self.call("glue simple output --algorithm=square")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (31, 15)))
        self.assertColor("output/simple.png", BLUE, ((0, 16), (15, 31)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '32px',
                        'height': '16px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 -16px',
                        'width': '16px',
                        'height': '16px'})

        # can grow right
        self.create_image("simple/red.png", RED, (24, 64))
        self.create_image("simple/blue.png", BLUE, (48, 32))
        code = self.call("glue simple output --algorithm=square")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (23, 63)))
        self.assertColor("output/simple.png", BLUE, ((24, 0), (63, 31)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '24px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-24px 0',
                        'width': '48px',
                        'height': '32px'})

        # can grow down
        self.create_image("simple/red.png", RED, (64, 24))
        self.create_image("simple/blue.png", BLUE, (32, 48))
        code = self.call("glue simple output --algorithm=square")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 23)))
        self.assertColor("output/simple.png", BLUE, ((0, 24), (31, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '24px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 -24px',
                        'width': '32px',
                        'height': '48px'})

    def test_algorithm_diagonal(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        self.create_image("simple/yellow.png", YELLOW)
        code = self.call("glue simple output --algorithm=diagonal")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", YELLOW, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((64, 64), (127, 127)))
        self.assertColor("output/simple.png", BLUE, ((128, 128), (191, 191)))

        self.assertCSS("output/simple.css", '.sprite-simple-yellow',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px -64px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-128px -128px',
                        'width': '64px',
                        'height': '64px'})

    def test_algorithm_horizontal(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        self.create_image("simple/yellow.png", YELLOW)
        code = self.call("glue simple output --algorithm=horizontal")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", YELLOW, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((64, 0), (127, 63)))
        self.assertColor("output/simple.png", BLUE, ((128, 0), (129, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-yellow',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-128px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_algorithm_horizontal_bottom(self) -> None:
        self.create_image("simple/red.png", RED, (64, 64))
        self.create_image("simple/blue.png", BLUE, (32, 32))
        self.create_image("simple/yellow.png", YELLOW, (16, 16))
        code = self.call("glue simple output --algorithm=horizontal-bottom")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 32), (95, 63)))
        self.assertColor("output/simple.png", YELLOW, ((96, 48), (111, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px -32px',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-yellow',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-96px -48px',
                        'width': '16px',
                        'height': '16px'})

    def test_algorithm_vertical(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        self.create_image("simple/yellow.png", YELLOW)
        code = self.call("glue simple output --algorithm=vertical")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", YELLOW, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((0, 64), (63, 127)))
        self.assertColor("output/simple.png", BLUE, ((0, 128), (63, 188)))

        self.assertCSS("output/simple.css", '.sprite-simple-yellow',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 -64px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 -128px',
                        'width': '64px',
                        'height': '64px'})

    def test_algorithm_vertical_right(self) -> None:
        self.create_image("simple/red.png", RED, (64, 64))
        self.create_image("simple/blue.png", BLUE, (32, 32))
        self.create_image("simple/yellow.png", YELLOW, (16, 16))
        code = self.call("glue simple output --algorithm=vertical-right")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((32, 64), (63, 95)))
        self.assertColor("output/simple.png", YELLOW, ((48, 96), (63, 111)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-32px -64px',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-yellow',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-48px -96px',
                        'width': '16px',
                        'height': '16px'})

    def test_no_img_with_img(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --no-img --img=folder")
        assert code == 0

        self.assertDoesNotExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(../folder/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(../folder/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_ordering(self) -> None:
        settings = {'crop': False, 'padding': '0', 'margin': '0', 'ratios': [1]}
        red_path = self.create_image("simple/red.png", RED, (64, 64))
        blue_path = self.create_image("simple/blue.png", BLUE, (32, 32))
        alpha_path = self.create_image("simple/alpha.png", YELLOW, (32, 32))

        with redirect_stdout(StringIO()):
            settings['algorithm'] = None

            # maxside
            settings['algorithm_ordering'] = 'maxside'
            red = Image(red_path, settings)
            blue = Image(blue_path, settings)
            assert red > blue

            # width
            settings['algorithm_ordering'] = 'width'
            red = Image(red_path, settings)
            blue = Image(blue_path, settings)
            assert red > blue

            # height
            settings['algorithm_ordering'] = 'height'
            red = Image(red_path, settings)
            blue = Image(blue_path, settings)
            assert red > blue

            # area
            settings['algorithm_ordering'] = 'area'
            red = Image(red_path, settings)
            blue = Image(blue_path, settings)
            assert red > blue

            # filename
            settings['algorithm_ordering'] = 'filename'
            red = Image(red_path, settings)
            blue = Image(blue_path, settings)
            alpha = Image(alpha_path, settings)
            assert red < blue
            assert blue < alpha

    def test_css(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --css=styles")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("styles/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("styles/simple.css", '.sprite-simple-red',
                       {'background-image': "url(../output/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("styles/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(../output/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_css_validation(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/sub/red.png", RED)
        code = self.call("glue simple output --recursive")
        assert code == 3

    def test_less(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --less")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.less")
        self.assertDoesNotExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        # In the future we should use less in order to validate
        # this output less files.

    def test_scss(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --scss")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.scss")
        self.assertDoesNotExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        # In the future we should use scss in order to validate
        # this output scss files.

    def test_namespace(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --namespace=style")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.style-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.style-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_empty_namespace(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --namespace=")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_sprite_namespace(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --sprite-namespace=custom")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-custom-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-custom-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_sprite_namespace_with_var(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --sprite-namespace=custom-{sprite_name}")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-custom-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-custom-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_empty_sprite_namespace(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --sprite-namespace=")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_empty_namespaces(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --sprite-namespace= --namespace=")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_url(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --url=http://static.domain.com/")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(http://static.domain.com/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(http://static.domain.com/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        code = self.call("glue simple output --url=/static/")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(/static/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(/static/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        code = self.call("glue simple --url=/custom/ --css=a/b/c --img=d/e/f")
        assert code == 0

        self.assertExists("d/e/f/simple.png")
        self.assertExists("a/b/c/simple.css")
        self.assertColor("d/e/f/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("d/e/f/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("a/b/c/simple.css", '.sprite-simple-red',
                       {'background-image': "url(/custom/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("a/b/c/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(/custom/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    @patch('glue.core.Sprite.hash')
    def test_cachebuster(self, mocked_hash: Mock) -> None:
        mocked_hash.__get__ = Mock(return_value="12345")
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --cachebuster")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png?12345)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png?12345)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    @patch('glue.core.Sprite.hash')
    def test_cachebuster_filename(self, mocked_hash: Mock) -> None:
        mocked_hash.__get__ = Mock(return_value="12345")
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --cachebuster-filename")
        assert code == 0

        self.assertExists("output/simple_12345.png")
        self.assertExists("output/simple_12345.css")
        self.assertColor("output/simple_12345.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple_12345.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple_12345.css", '.sprite-simple-red',
                       {'background-image': "url(simple_12345.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple_12345.css", '.sprite-simple-blue',
                       {'background-image': "url(simple_12345.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    @patch('glue.core.Sprite.hash')
    def test_cachebuster_filename_only_sprites(self, mocked_hash: Mock) -> None:
        mocked_hash.__get__ = Mock(return_value="12345")
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --cachebuster-filename-only-sprites")
        assert code == 0

        self.assertExists("output/simple_12345.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple_12345.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple_12345.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple_12345.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple_12345.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_cachebuster_args_error(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)

        msg = "glue: error: You can't use --cachebuster, --cachebuster-filename or --cachebuster-filename-only-sprites at the same time."
        with self.assertParserError(msg):
            self.call("glue simple output --cachebuster --cachebuster-filename --cachebuster-filename-only-sprites")
        with self.assertParserError(msg):
            self.call("glue simple output --cachebuster --cachebuster-filename")
        with self.assertParserError(msg):
            self.call("glue simple output --cachebuster --cachebuster-filename-only-sprites")
        with self.assertParserError(msg):
            self.call("glue simple output --cachebuster-filename --cachebuster-filename-only-sprites")

    def test_separator_simple(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --separator=-")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_separator_camelcase(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --separator=camelcase")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.spriteSimpleRed',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.spriteSimpleBlue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    @patch('glue.core.Sprite.hash')
    def test_css_template(self, mocked_hash: Mock) -> None:
        mocked_hash.__get__ = Mock(return_value="12345")
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        with open('template.jinja', 'w') as f:
            f.write("custom css template for {{ hash }}")

        code = self.call("glue simple output --css-template=template.jinja")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        with open('output/simple.css', encoding='utf-8-sig') as f:
            content = f.read()
            assert content == f"custom css template for {12345}"

    @patch('glue.core.Sprite.hash')
    def test_less_template(self, mocked_hash: Mock) -> None:
        mocked_hash.__get__ = Mock(return_value="12345")
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        with open('template.jinja', 'w') as f:
            f.write("custom less template for {{ hash }}")

        code = self.call("glue simple output --less --less-template=template.jinja")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.less")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        with open('output/simple.less', encoding='utf-8-sig') as f:
            content = f.read()
            assert content == f"custom less template for {12345}"

    @patch('glue.core.Sprite.hash')
    def test_scss_template(self, mocked_hash: Mock) -> None:
        mocked_hash.__get__ = Mock(return_value="12345")
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        with open('template.jinja', 'w') as f:
            f.write("custom scss template for {{ hash }}")

        code = self.call("glue simple output --scss --scss-template=template.jinja")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.scss")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        with open('output/simple.scss', encoding='utf-8-sig') as f:
            content = f.read()
            assert content == f"custom scss template for {12345}"

    def test_html(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --html")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertExists("output/simple.html")

    def test_json(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --json")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.json")
        with open('output/simple.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['frames'], list)
            assert {f['filename'] for f in data['frames']} == {'blue.png', 'red.png'}

        # Rebuild in order to test the ``needs_rebuild`` method
        code, output = self.call("glue simple output --json", True)
        assert code == 0
        for format_name in ('img', 'json'):
            assert f"\nFormat '{format_name}' for sprite 'simple' already exists...\n" in output

        # Rebuild with different option in order to test the ``needs_rebuild`` method
        code = self.call("glue simple output --json --json-format=hash")
        with open('output/simple.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['frames'], dict)
            assert data['frames'].keys() == {'blue.png', 'red.png'}

    def test_json_ratios(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --json --retina")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.json")
        self.assertExists("output/simple@2x.png")
        self.assertExists("output/simple@2x.json")

        with open('output/simple.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['frames'], list)

        with open('output/simple@2x.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['frames'], list)

    def test_json_hash(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --json --json-format=hash")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.json")
        with open('output/simple.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['frames'], dict)

    def test_img(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --img=images")
        assert code == 0

        self.assertExists("images/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("images/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("images/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(../images/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(../images/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_no_img(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --no-img")
        assert code == 0

        self.assertDoesNotExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_crop(self) -> None:
        self.create_image("simple/red.png", RED, margin=4)
        self.create_image("simple/blue.png", BLUE, margin=4)
        code = self.call("glue simple output --crop")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_crop_dirty_transparent_images(self) -> None:
        WHITE_TRANSPARENT = (255, 255, 255, 0)
        self.create_image("simple/red.png", margin=4, margin_color=WHITE_TRANSPARENT)
        self.create_image("simple/blue.png", BLUE, margin=4, margin_color=WHITE_TRANSPARENT)
        code = self.call("glue simple output --crop")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_padding(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)

        # Simple padding
        code = self.call("glue simple output --padding=4")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((4, 4), (67, 67)))
        self.assertColor("output/simple.png", BLUE, ((76, 4), (139, 67)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '72px',
                        'height': '72px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-72px 0',
                        'width': '72px',
                        'height': '72px'})

        # Double padding
        code = self.call("glue simple output --padding=2,4")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((4, 2), (67, 65)))
        self.assertColor("output/simple.png", BLUE, ((76, 2), (139, 65)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '72px',
                        'height': '68px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-72px 0',
                        'width': '72px',
                        'height': '68px'})

        # Triple padding
        code = self.call("glue simple output --padding=2,4,6")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((4, 2), (67, 65)))
        self.assertColor("output/simple.png", BLUE, ((76, 2), (139, 65)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '72px',
                        'height': '72px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-72px 0',
                        'width': '72px',
                        'height': '72px'})

        # Full padding
        code = self.call("glue simple output --padding=2,4,6,8")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((8, 2), (67, 65)))
        self.assertColor("output/simple.png", BLUE, ((84, 2), (147, 65)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '76px',
                        'height': '72px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-76px 0',
                        'width': '76px',
                        'height': '72px'})

    def test_margin(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)

        # Simple margin
        code = self.call("glue simple output --margin=4")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((4, 4), (67, 67)))
        self.assertColor("output/simple.png", BLUE, ((76, 4), (139, 67)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-4px -4px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-76px -4px',
                        'width': '64px',
                        'height': '64px'})

        # Double margin
        code = self.call("glue simple output --margin=2,4")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((4, 2), (67, 65)))
        self.assertColor("output/simple.png", BLUE, ((76, 2), (139, 65)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-4px -2px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-76px -2px',
                        'width': '64px',
                        'height': '64px'})

        # Triple margin
        code = self.call("glue simple output --margin=2,4,6")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((4, 2), (67, 65)))
        self.assertColor("output/simple.png", BLUE, ((76, 2), (139, 65)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-4px -2px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-76px -2px',
                        'width': '64px',
                        'height': '64px'})

        # Full margin
        code = self.call("glue simple output --margin=2,4,6,8")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((8, 2), (67, 65)))
        self.assertColor("output/simple.png", BLUE, ((84, 2), (147, 65)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-8px -2px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-84px -2px',
                        'width': '64px',
                        'height': '64px'})

        # No margin
        code = self.call("glue simple output --margin=")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

    def test_png8(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --png8")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")

        image = PILImage.open("output/simple.png")
        assert image.mode == 'P'
        assert image.getpixel((0, 0)) == 0
        assert image.getpixel((63, 63)) == 0
        assert image.getpixel((64, 0)) == 1
        assert image.getpixel((127, 63)) == 1

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_retina(self) -> None:

        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --retina")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple@2x.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((0, 0), (31, 31)), .1)
        self.assertColor("output/simple.png", BLUE, ((31, 0), (63, 31)), .1)
        self.assertColor("output/simple@2x.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple@2x.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-32px 0',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple@2x.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'background-size': '64px 32px',
                        '-webkit-background-size': '64px 32px',
                        '-moz-background-size': '64px 32px',
                        'width': '32px',
                        'height': '32px'}, ratio=2)

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple@2x.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-32px 0',
                        'background-size': '64px 32px',
                        '-webkit-background-size': '64px 32px',
                        '-moz-background-size': '64px 32px',
                        'width': '32px',
                        'height': '32px'}, ratio=2)

    def test_retina_url(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --retina --url=http://static.domain.com/")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple@2x.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((0, 0), (31, 31)), .1)
        self.assertColor("output/simple.png", BLUE, ((31, 0), (63, 31)), .1)
        self.assertColor("output/simple@2x.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple@2x.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(http://static.domain.com/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(http://static.domain.com/simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-32px 0',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(http://static.domain.com/simple@2x.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'background-size': '64px 32px',
                        '-webkit-background-size': '64px 32px',
                        '-moz-background-size': '64px 32px',
                        'width': '32px',
                        'height': '32px'}, ratio=2)

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(http://static.domain.com/simple@2x.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-32px 0',
                        'background-size': '64px 32px',
                        '-webkit-background-size': '64px 32px',
                        '-moz-background-size': '64px 32px',
                        'width': '32px',
                        'height': '32px'}, ratio=2)

    @patch('glue.core.Sprite.hash')
    def test_retina_cachebuster(self, mocked_hash: Mock) -> None:
        mocked_hash.__get__ = Mock(return_value="12345")

        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --retina --cachebuster")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple@2x.png")
        self.assertExists("output/simple.css")

        self.assertColor("output/simple.png", RED, ((0, 0), (31, 31)), .1)
        self.assertColor("output/simple.png", BLUE, ((31, 0), (63, 31)), .1)
        self.assertColor("output/simple@2x.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple@2x.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png?12345)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png?12345)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-32px 0',
                        'width': '32px',
                        'height': '32px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple@2x.png?12345)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'background-size': '64px 32px',
                        '-webkit-background-size': '64px 32px',
                        '-moz-background-size': '64px 32px',
                        'width': '32px',
                        'height': '32px'}, ratio=2)

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple@2x.png?12345)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-32px 0',
                        'background-size': '64px 32px',
                        '-webkit-background-size': '64px 32px',
                        '-moz-background-size': '64px 32px',
                        'width': '32px',
                        'height': '32px'}, ratio=2)

    def test_cocos2d(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --cocos2d")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.plist")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        with open("output/simple.plist", 'rb') as f:
            meta = plistlib.load(f)
        assert set(meta.keys()) == {'frames', 'metadata'}
        assert set(meta['frames'].keys()) == {'blue.png', 'red.png'}

        # Rebuild with change in order to test the ``needs_rebuild`` method
        self.create_image("simple/green.png", GREEN)
        code = self.call("glue simple output --cocos2d")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.plist")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", GREEN, ((64, 0), (127, 63)))
        self.assertColor("output/simple.png", BLUE, ((0, 64), (63, 127)))

        with open("output/simple.plist", 'rb') as f:
            meta = plistlib.load(f)
        assert set(meta.keys()) == {'frames', 'metadata'}
        assert set(meta['frames'].keys()) == {'blue.png', 'green.png', 'red.png'}

        # Rebuild in order to test the ``needs_rebuild`` method
        code, output = self.call("glue simple output --cocos2d", True)
        assert code == 0
        for format_name in ('img', 'cocos2d'):
            assert f"\nFormat '{format_name}' for sprite 'simple' already exists...\n" in output

    @patch('glue.managers.simple.SimpleManager.process')
    def test_debug(self, mock_process: Mock) -> None:
        mock_process.side_effect = Exception("Error!")
        os.mkdir('simple')
        with redirect_stderr(StringIO()) as err:
            code, output = self.call("glue simple output", capture=True)
        error = err.getvalue()
        err.close()
        assert code == 1
        assert output == ''
        assert "\nException: Error!\n" in error

    def test_custom_paths(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple --css=output --img=output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", RED, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLUE, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_sprite_config_files(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/sub/blue.png", BLUE)
        with open('simple/sprite.conf', 'w') as f:
            f.write("[sprite]\nrecursive=true\n")

        code = self.call("glue simple output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", BLUE, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_image_config_files(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)

        with open('simple/sprite.conf', 'w') as f:
            f.write("[blue.png]\nmargin=4\n")

        code = self.call("glue simple output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", BLUE, ((4, 4), (67, 67)))
        self.assertColor("output/simple.png", RED, ((72, 0), (135, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-blue',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-4px -4px',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-red',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-72px 0',
                        'width': '64px',
                        'height': '64px'})

    def test_pseudo_class(self) -> None:
        self.create_image("simple/button.png", RED)
        self.create_image("simple/button__hover.png", BLUE)
        code = self.call("glue simple output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", BLUE, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-button',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-button:hover',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

    def test_multiple_pseudo_class(self) -> None:
        self.create_image("simple/button.png", RED)
        self.create_image("simple/button__hover__before.png", BLUE)
        code = self.call("glue simple output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", BLUE, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-button',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-button:hover:before',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

    def test_custom_pseudo_class_separator(self) -> None:
        self.create_image("simple/button.png", RED)
        self.create_image("simple/button_hover.png", BLUE)
        code = self.call("glue simple output --pseudo-class-separator=_")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", BLUE, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", RED, ((64, 0), (127, 63)))

        self.assertCSS("output/simple.css", '.sprite-simple-button',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '-64px 0',
                        'width': '64px',
                        'height': '64px'})

        self.assertCSS("output/simple.css", '.sprite-simple-button:hover',
                       {'background-image': "url(simple.png)",
                        'background-repeat': 'no-repeat',
                        'background-position': '0 0',
                        'width': '64px',
                        'height': '64px'})

    def test_no_css(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --no-css")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertDoesNotExists("output/simple.css")

    def test_no_css_with_css(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --no-css --css=folder")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertDoesNotExists("output/folder/simple.css")

    def test_no_css_validation(self) -> None:
        """Test that CSS validations does not run if --no-css is present."""
        self.create_image("simple/red.png", RED)
        self.create_image("simple/red~.png", RED)
        code = self.call("glue simple output --no-css")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertDoesNotExists("output/simple.css")

    def test_caat(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --caat")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.json")
        with open('output/simple.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['sprites'], dict)

    def test_caat_ratios(self) -> None:
        self.create_image("simple/red.png", RED)
        self.create_image("simple/blue.png", BLUE)
        code = self.call("glue simple output --caat --retina")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.json")
        self.assertExists("output/simple@2x.png")
        self.assertExists("output/simple@2x.json")

        with open('output/simple.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['sprites'], dict)

        with open('output/simple@2x.json', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
            assert isinstance(data['sprites'], dict)

    def test_unreadable(self) -> None:
        os.mkdir('simple')

        with open("simple/invalid.png", "wb") as img:
            img.write(b'INVALID')
        with redirect_stderr(StringIO()) as err:
            code = self.call("glue simple output")
        error = err.getvalue()
        err.close()
        assert code == 2
        assert "Error: PIL failed to decode image: " in error

    def test_8bit_img(self) -> None:
        os.mkdir('simple')

        image = PILImage.new('L', (64, 64), 0)
        image.save('simple/black.png')
        image = PILImage.new('L', (64, 64), 255)
        image.save('simple/white.png')
        image = PILImage.new('L', (64, 64), 0)
        image.info['transparency'] = 0
        for y in range(64):
            image.putpixel((63, y), 128)
        image.save('simple/alpha.png')

        code = self.call("glue simple output")
        assert code == 0

        self.assertExists("output/simple.png")
        self.assertExists("output/simple.css")
        self.assertColor("output/simple.png", WHITE, ((0, 0), (63, 63)))
        self.assertColor("output/simple.png", BLACK, ((64, 0), (127, 63)))
        self.assertColor("output/simple.png", TRANSPARENT, ((0, 64), (62, 127)))
        self.assertColor("output/simple.png", GREY, ((63, 64), (63, 127)))


if __name__ == '__main__': # pragma: no cover
    unittest.main()

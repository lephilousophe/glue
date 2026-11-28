from __future__ import annotations

import argparse
import os
from collections import OrderedDict
from typing import Any, TypedDict

from .base import BaseJSONFormat


class Size(TypedDict):
    w: int
    h: int

class Rect(TypedDict):
    x: int
    y: int
    w: int
    h: int

class JSONFrame(TypedDict):
    filename: str
    frame: Rect
    rotated: bool
    trimmed: bool
    spriteSourceSize: Rect
    sourceSize: Size

class JSONMeta(TypedDict):
    version: str
    hash: str
    name: str
    sprite_path: str
    sprite_filename: str
    width: int
    height: int

class JSONSchema(TypedDict):
    frames: list[JSONFrame] | dict[str, JSONFrame] | None
    meta: JSONMeta

class JSONFormat(BaseJSONFormat):

    extension = 'json'
    build_per_ratio = True

    @classmethod
    def populate_argument_parser(cls, parser: argparse.ArgumentParser) -> None:
        group = parser.add_argument_group("JSON format options")

        group.add_argument("--json",
                           dest="json_dir",
                           nargs='?',
                           const=True,
                           default=os.environ.get('GLUE_JSON', False), # ruff: ignore [invalid-envvar-default]
                           metavar='DIR',
                           help="Generate JSON files and optionally where")

        group.add_argument("--json-format",
                           dest="json_format",
                           metavar='NAME',
                           type=str,
                           default=os.environ.get('GLUE_JSON_FORMAT', 'array'),
                           choices=['array', 'hash'],
                           help=("JSON structure format (array, hash)"))

    def get_context(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context(*args, **kwargs)

        frames: OrderedDict[str, JSONFrame] = OrderedDict([(i['filename'], {'filename': i['filename'],
                                        'frame': {'x': i['x'],
                                                  'y': i['y'],
                                                  'w': i['width'],
                                                  'h': i['height']},
                                        'rotated': False,
                                        'trimmed': False,
                                        'spriteSourceSize': {'x': i['x'],
                                                             'y': i['y'],
                                                             'w': i['width'],
                                                             'h': i['height']},
                                        'sourceSize': {'w': i['original_width'],
                                                       'h': i['original_height']}}) for i in context['images']])

        data: dict[str, Any] = OrderedDict(frames=None, meta={'version': context['version'],
                                       'hash': context['hash'],
                                       'name': context['name'],
                                       'sprite_path': context['sprite_path'],
                                       'sprite_filename': context['sprite_filename'],
                                       'width': context['width'],
                                       'height': context['height']})

        if self.sprite.config['json_format'] == 'array':
            data['frames'] = list(frames.values())
        else:
            data['frames'] = frames

        return data

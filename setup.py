# The MIT License (MIT)
# Copyright © 2024 PromptPort

import re
import os
import codecs
from os import path
from setuptools import setup, find_packages


def read_requirements(path):
    with open(path, "r") as f:
        lines = f.read().splitlines()
    reqs = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("git+") or "@" in line:
            pkg = re.search(r"#egg=([\w\-_]+)", line)
            if pkg:
                reqs.append(pkg.group(1))
        else:
            reqs.append(line)
    return reqs


here = path.abspath(path.dirname(__file__))

with open(path.join(here, "README.md"), encoding="utf-8") as f:
    long_description = f.read()

with codecs.open(
    os.path.join(here, "prompttao/__init__.py"), encoding="utf-8"
) as f:
    version_match = re.search(
        r'^__version__ = [\'"]([^\'"]*)[\'"]', f.read(), re.M
    )
    version_string = version_match.group(1)

setup(
    name="prompt-tao",
    version=version_string,
    description="PromptPort TAO Subnet — Bittensor subnet for decentralized Prompt asset evaluation",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/kydlikebtc/prompt-tao",
    author="PromptPort",
    author_email="",
    packages=find_packages(exclude=["tests*", "docs*", "scripts*"]),
    include_package_data=True,
    python_requires=">=3.10",
    install_requires=read_requirements("requirements.txt"),
    entry_points={
        "console_scripts": [
            "prompttao-miner=neurons.miner:main",
            "prompttao-validator=neurons.validator:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3 :: Only",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
    ],
)

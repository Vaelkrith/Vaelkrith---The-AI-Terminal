from setuptools import setup

setup(
    name="vaelkrith",
    version="0.2.0",
    description="AI-powered terminal shell for developers",
    author="Bhavyan Gupta",
    author_email="bhavyan1499a@gmail.com",
    url="https://github.com/Vaelkrith/Vaelkrith---The-AI-Terminal",
    py_modules=["vaelkrith"],
    install_requires=[
        "httpx>=0.27",
        "rich>=13.0",
        "colorama>=0.4",
        "prompt-toolkit>=3.0",
    ],
    entry_points={
        "console_scripts": [
            "vaelkrith=vaelkrith:main",
        ],
    },
    python_requires=">=3.10",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Environment :: Console",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: Microsoft :: Windows",
        "Programming Language :: Python :: 3",
        "Topic :: System :: Shells",
        "Topic :: Software Development",
    ],
)

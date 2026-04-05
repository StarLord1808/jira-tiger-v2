from setuptools import setup, find_packages

# Read requirements from requirements.txt
with open('requirements.txt') as f:
    requirements = [line.strip() for line in f if line.strip() and not line.startswith('#')]

setup(
    name="jira-progress-reporter",
    version="0.2.0",
    packages=find_packages(include=["src", "src.*"]),
    install_requires=requirements
)

#pip install -e .

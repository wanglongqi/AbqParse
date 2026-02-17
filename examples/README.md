# AbqParser Examples

This directory contains examples demonstrating how to use the AbqParser package.

## Running Examples

First, add the package to your Python path:

```bash
# From the abqparser directory
export PYTHONPATH=$PWD/src:$PYTHONPATH

# Or install in development mode
pip install -e .
```

## Examples

### 01_basic_usage.py
Basic workflow: Parse → NumPy → VTK export

```bash
python examples/01_basic_usage.py
```

### 02_parse_string.py
Parse INP content from a string

```bash
python examples/02_parse_string.py
```

### 03_large_file.py
Process large file (master.inp with 264K nodes)

```bash
python examples/03_large_file.py
```

### 04_materials.py
Access and display material properties

```bash
python examples/04_materials.py
```

## Output

VTK files are saved to `examples/output/`

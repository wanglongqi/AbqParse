"""
AbqParser - High-Performance Abaqus INP Parser

A robust Python package for parsing Abaqus .inp files with support for:
- Full Abaqus keyword library (Materials, Steps, Assemblies)
- Hierarchical block nesting (*STEP...*END STEP, *PART...*END PART)
- *INCLUDE resolution with multi-threading
- NumPy integration for high-performance data handling
- HDF5 and VTK export for visualization
"""

__version__ = "1.0.0"
__author__ = "AbqParser Team"

from .core_parser import AbaqusParser, ParseOptions, AbaqusParseError
from .material_manager import MaterialManager, MaterialAccessor
from .numpy_handler import NumpyHandler
from .export_suite import ExportSuite, ExportOptions

__all__ = [
    "AbaqusParser",
    "ParseOptions", 
    "AbaqusParseError",
    "MaterialManager",
    "MaterialAccessor",
    "NumpyHandler",
    "ExportSuite",
    "ExportOptions",
]

"""
Material Manager for Abaqus INP Parser
Handles hierarchical mapping of material properties and validation.
"""

from typing import Any, Dict, List, Optional, Union
from dataclasses import dataclass, field
from enum import Enum
import re


class MaterialType(Enum):
    ISOTROPIC = "ISOTROPIC"
    ORTHOTROPIC = "ORTHOTROPIC"
    ANISOTROPIC = "ANISOTROPIC"
    HYPERELASTIC = "HYPERELASTIC"
    HYPERFOAM = "HYPERFOAM"
    VISCOELASTIC = "VISCOELASTIC"
    USER = "USER"


MATERIAL_PROPERTY_TYPES = {
    'ELASTIC': {
        'TYPE': ['ISOTROPIC', 'ORTHOTROPIC', 'ANISOTROPIC', 'ENGINEERING CONSTANTS'],
        'DEPENDENCIES': 0,
    },
    'PLASTIC': {
        'TYPE': ['ISOTROPIC', 'KINEMATIC', 'COMBINED', 'USER'],
        'DEPENDENCIES': 0,
    },
    'DENSITY': {'TYPE': None},
    'EXPANSION': {
        'TYPE': ['ISOTROPIC', 'ORTHOTROPIC', 'ANISOTROPIC'],
        'DEPENDENCIES': 0,
    },
    'CONDUCTIVITY': {
        'TYPE': ['ISOTROPIC', 'ORTHOTROPIC'],
        'DEPENDENCIES': 0,
    },
    'SPECIFIC HEAT': {'TYPE': None},
    'HYPERELASTIC': {
        'TYPE': ['NEO HOOKEAN', 'MOONEY RIVLIN', 'POLYNOMIAL', 'OGDEN', 'ARRUDA BOYCE', 'VAN DER WAALS', 'YEOH', 'USER'],
    },
    'HYPERFOAM': {
        'TYPE': ['NEO HOOKEAN', 'POLYNOMIAL', 'OGDEN'],
    },
    'VISCOELASTIC': {
        'TYPE': ['TIME DOMAIN', 'FREQUENCY DOMAIN', 'PRONY', 'GENERALIZED MAXWELL'],
    },
    'DAMAGE': {'TYPE': ['DUCTILE', 'BRITTLE', 'MAXPS', 'TMS']},
    'DAMAGE EVOLUTION': {'TYPE': ['ENERGY', 'DISPLACEMENT']},
    'CREEP': {'TYPE': ['BAILEY NORTON', 'TIME HARDENING', 'STRAIN HARDENING', 'USER']},
    'RATE DEPENDENT': {'TYPE': ['VISCOUS', 'PERZYYA', 'POWER LAW', 'JOHNSON COOK']},
    'MOHR COULOMB': {'TYPE': ['LINEAR', 'HYPERBOLIC', 'EXPONENTIAL']},
    'DRUCKER PRAGER': {'TYPE': ['LINEAR', 'HYPERBOLIC', 'EXPONENTIAL']},
}


@dataclass
class MaterialProperty:
    keyword: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    data: List[List[float]] = field(default_factory=list)
    temperature_dependent: bool = False
    field_dependencies: int = 0


@dataclass
class Material:
    name: str
    properties: Dict[str, MaterialProperty] = field(default_factory=dict)
    description: Optional[str] = None


class MaterialManager:
    """
    Manages material property parsing, validation, and hierarchical mapping.
    """

    def __init__(self):
        self._materials: Dict[str, Material] = {}
        self._current_material: Optional[Material] = None
        self._current_property: Optional[MaterialProperty] = None

    def start_material(self, name: str, parameters: Optional[Dict[str, Any]] = None):
        """Start a new material block."""
        self._current_material = Material(
            name=name,
            description=parameters.get('DESCRIPTION') if parameters else None
        )
        self._current_property = None

    def add_property(self, keyword: str, parameters: Optional[Dict[str, Any]] = None):
        """Add a property to the current material."""
        if self._current_material is None:
            return

        keyword = keyword.upper()
        prop = MaterialProperty(
            keyword=keyword,
            parameters=parameters or {}
        )

        if keyword in MATERIAL_PROPERTY_TYPES:
            prop_spec = MATERIAL_PROPERTY_TYPES[keyword]
            if prop_spec.get('TYPE'):
                prop_type = parameters.get('TYPE') if parameters else None
                if prop_type:
                    prop_type = prop_type.upper()

        self._current_material.properties[keyword] = prop
        self._current_property = prop

    def add_data_line(self, data: List[Union[int, float]]):
        """Add a data line to the current property."""
        if self._current_property is not None:
            self._current_property.data.append([float(x) for x in data])

            num_deps = self._infer_dependencies(data)
            if num_deps > self._current_property.field_dependencies:
                self._current_property.field_dependencies = num_deps

    def end_material(self) -> Optional[Material]:
        """End current material and return it."""
        if self._current_material:
            mat = self._current_material
            self._materials[mat.name] = mat
            self._current_material = None
            self._current_property = None
            return mat
        return None

    def _infer_dependencies(self, data: List[Union[int, float]]) -> int:
        """Infer number of field dependencies from data line."""
        if len(data) <= 1:
            return 0

        first_val = float(data[0])
        for val in data[1:]:
            if float(val) != first_val:
                break
        else:
            return 0

        if len(data) >= 2:
            if data[1] != data[0]:
                return 1

        return 0

    def get_material(self, name: str) -> Optional[Material]:
        """Get a material by name."""
        return self._materials.get(name)

    def get_all_materials(self) -> Dict[str, Material]:
        """Get all materials."""
        return self._materials

    def validate_materials(self) -> List[str]:
        """Validate all materials and return warnings."""
        warnings = []

        for name, mat in self._materials.items():
            if not mat.properties:
                warnings.append(f"Material '{name}' has no properties")

            for prop_name, prop in mat.properties.items():
                if prop_name in MATERIAL_PROPERTY_TYPES:
                    spec = MATERIAL_PROPERTY_TYPES[prop_name]
                    if spec.get('TYPE'):
                        prop_type = prop.parameters.get('TYPE', '').upper()
                        if prop_type and prop_type not in spec['TYPE']:
                            warnings.append(
                                f"Material '{name}': Unknown TYPE '{prop_type}' for {prop_name}"
                            )

                    if prop.data:
                        if prop_name == 'ELASTIC':
                            expected_cols = self._get_elastic_columns(prop.parameters)
                            if expected_cols and len(prop.data[0]) != expected_cols:
                                warnings.append(
                                    f"Material '{name}': {prop_name} expects {expected_cols} columns, got {len(prop.data[0])}"
                                )

        return warnings

    def _get_elastic_columns(self, params: Dict[str, Any]) -> Optional[int]:
        """Get expected column count for ELASTIC property."""
        prop_type = params.get('TYPE', 'ISOTROPIC').upper()

        if prop_type == 'ISOTROPIC':
            return 2
        elif prop_type == 'ORTHOTROPIC':
            return 6
        elif prop_type == 'ANISOTROPIC':
            return 21
        elif prop_type == 'ENGINEERING CONSTANTS':
            return 9

        return None

    def to_dict(self) -> Dict[str, Any]:
        """Convert all materials to dictionary format."""
        result = {}
        for name, mat in self._materials.items():
            result[name] = {
                'description': mat.description,
                'properties': {}
            }
            for prop_name, prop in mat.properties.items():
                result[name]['properties'][prop_name] = {
                    'parameters': prop.parameters,
                    'data': prop.data,
                    'temperature_dependent': prop.temperature_dependent,
                    'field_dependencies': prop.field_dependencies,
                }
        return result

    def get_property_value(self, material_name: str, property_name: str, 
                           temperature: Optional[float] = None) -> Optional[Any]:
        """Get a specific property value, optionally at a given temperature."""
        mat = self.get_material(material_name)
        if not mat or property_name not in mat.properties:
            return None

        prop = mat.properties[property_name]
        if not prop.data:
            return None

        if temperature is None:
            return prop.data[0] if prop.data else None

        for row in prop.data:
            if len(row) > 0:
                row_temp = row[0]
                if abs(row_temp - temperature) < 1e-6:
                    return row[1:] if len(row) > 1 else row

        return None


class MaterialAccessor:
    """
    Pythonic API for accessing material properties.
    Usage: model['MATERIALS']['Steel'].elastic.modulus
    """

    def __init__(self, materials: Dict[str, Material]):
        self._materials = materials

    def __getitem__(self, key: str):
        if key in self._materials:
            return MaterialPropertyAccessor(self._materials[key])
        raise KeyError(f"Material '{key}' not found")

    def __iter__(self):
        return iter(self._materials)

    def __len__(self):
        return len(self._materials)

    def keys(self):
        return self._materials.keys()

    def items(self):
        return self._materials.items()


class MaterialPropertyAccessor:
    """Accessor for material properties."""

    def __init__(self, material: Material):
        self._material = material
        self._name = material.name
        self._properties = material.properties

        for prop_name, prop in material.properties.items():
            accessor_name = prop_name.lower().replace(' ', '_')
            setattr(self, accessor_name, PropertyValueAccessor(prop))

    def __getitem__(self, key: str):
        key_upper = key.upper()
        if key_upper in self._properties:
            return PropertyValueAccessor(self._properties[key_upper])
        raise KeyError(f"Property '{key}' not found")

    def __iter__(self):
        return iter(self._properties)

    def keys(self):
        return self._properties.keys()

    @property
    def name(self):
        return self._name


class PropertyValueAccessor:
    """Accessor for individual property values."""

    def __init__(self, prop: MaterialProperty):
        self._prop = prop

    @property
    def data(self):
        return self._prop.data

    @property
    def parameters(self):
        return self._prop.parameters

    @property
    def modulus(self):
        """Get Young's modulus (for ISOTROPIC elastic)."""
        if self._prop.data and len(self._prop.data[0]) >= 2:
            return self._prop.data[0][1]
        return None

    @property
    def poisson(self):
        """Get Poisson's ratio (for ISOTROPIC elastic)."""
        if self._prop.data and len(self._prop.data[0]) >= 3:
            return self._prop.data[0][2]
        return None

    @property
    def density(self):
        """Get density value."""
        if self._prop.data and len(self._prop.data[0]) >= 1:
            return self._prop.data[0][0]
        return None

    def __getitem__(self, idx):
        return self._prop.data[idx] if idx < len(self._prop.data) else None

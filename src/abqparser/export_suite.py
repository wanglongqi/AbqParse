"""
Export Suite for Abaqus INP Parser
HDF5 and VTK export implementations for mesh and model data.
"""

import os
from typing import Any, Dict, List, Optional, Tuple, Union
from dataclasses import dataclass
import warnings

import numpy as np

try:
    import h5py
    HAS_H5PY = True
except ImportError:
    HAS_H5PY = False
    warnings.warn("h5py not installed. HDF5 export will not be available.")


VTK_CELL_TYPES = {
    'POINT': 1,
    'LINE': 3,
    'TRI': 5,
    'QUAD': 9,
    'TET': 10,
    'HEX': 12,
    'WEDGE': 13,
    'PYRAMID': 14,
    # Shell elements
    'S3': 5,
    'S4': 9,
    'S4R': 9,
    'S4R5': 9,
    'S6': 5,
    'S8': 9,
    'S8R': 9,
    'S8R5': 9,
    # 3D solid elements
    'C3D4': 10,
    'C3D4T': 10,
    'C3D6': 13,
    'C3D6T': 13,
    'C3D8': 12,
    'C3D8R': 12,
    'C3D8I': 12,
    'C3D8IH': 12,
    'C3D8RT': 12,
    'C3D8T': 12,
    'C3D10': 10,
    'C3D10M': 10,
    'C3D10T': 10,
    'C3D15': 13,
    'C3D15T': 13,
    'C3D20': 12,
    'C3D20R': 12,
    'C3D20T': 12,
    'C3D27': 12,
    'C3D27R': 12,
    # Truss/Beam elements
    'T2D2': 3,
    'T2D2E': 3,
    'T2D3': 5,
    'T3D2': 3,
    'T3D2H': 3,
    'T3D3': 5,
    'T3D3H': 5,
}


@dataclass
class ExportOptions:
    compression: str = 'gzip'
    compression_level: int = 6
    precision: int = 8
    vtk_format: str = 'legacy'


class HDF5Exporter:
    """
    Export parsed Abaqus model to HDF5 format.
    Stores large arrays as datasets, metadata as attributes.
    """

    def __init__(self, options: Optional[ExportOptions] = None):
        if not HAS_H5PY:
            raise ImportError("h5py required for HDF5 export. Install: pip install h5py")
        self.options = options or ExportOptions()

    def export(self, model: Dict[str, Any], output_path: str):
        """
        Export model to HDF5 file.

        Args:
            model: Parsed model dictionary
            output_path: Output HDF5 file path
        """
        with h5py.File(output_path, 'w') as f:
            self._export_metadata(f, model)
            self._export_nodes(f, model.get('nodes', {}))
            self._export_elements(f, model.get('elements', {}))
            self._export_materials(f, model.get('materials', {}))
            self._export_parts(f, model.get('parts', {}))
            self._export_assemblies(f, model.get('assemblies', {}))
            self._export_steps(f, model.get('steps', {}))
            self._export_other(f, model.get('other', {}))

    def _export_metadata(self, f: h5py.File, model: Dict[str, Any]):
        meta_group = f.create_group('metadata')
        metadata = model.get('metadata', {})
        for key, val in metadata.items():
            meta_group.attrs[key] = str(val) if not isinstance(val, (int, float, str)) else val

    def _export_nodes(self, f: h5py.File, nodes: Dict[str, Any]):
        if not nodes:
            return

        nodes_group = f.create_group('nodes')

        for name, node_data in nodes.items():
            node_group = nodes_group.create_group(name)
            node_group.attrs['name'] = name

            if isinstance(node_data, dict):
                if 'ids' in node_data and 'coords' in node_data:
                    node_group.create_dataset('ids', data=node_data['ids'], compression=self.options.compression)
                    node_group.create_dataset('coordinates', data=node_data['coords'], compression=self.options.compression)
                elif 'data' in node_data:
                    data = np.array(node_data['data'])
                    node_group.create_dataset('data', data=data, compression=self.options.compression)
            elif isinstance(node_data, list):
                data = np.array(node_data)
                node_group.create_dataset('data', data=data, compression=self.options.compression)

    def _export_elements(self, f: h5py.File, elements: Dict[str, Any]):
        if not elements:
            return

        elements_group = f.create_group('elements')

        for name, elem_data in elements.items():
            elem_group = elements_group.create_group(name)
            elem_group.attrs['name'] = name

            if isinstance(elem_data, dict):
                if 'ids' in elem_data and 'nodes' in elem_data:
                    elem_group.create_dataset('ids', data=elem_data['ids'], compression=self.options.compression)
                    elem_group.create_dataset('connectivity', data=elem_data['nodes'], compression=self.options.compression)
                    if 'type' in elem_data:
                        elem_group.attrs['type'] = elem_data['type']
                elif 'data' in elem_data:
                    data = np.array(elem_data['data'])
                    elem_group.create_dataset('data', data=data, compression=self.options.compression)
            elif isinstance(elem_data, list):
                data = np.array(elem_data)
                elem_group.create_dataset('data', data=data, compression=self.options.compression)

    def _export_materials(self, f: h5py.File, materials: Dict[str, Any]):
        if not materials:
            return

        materials_group = f.create_group('materials')

        for name, mat_data in materials.items():
            mat_group = materials_group.create_group(name)
            mat_group.attrs['name'] = name

            if isinstance(mat_data, dict):
                for prop_name, prop_data in mat_data.items():
                    if isinstance(prop_data, dict):
                        prop_group = mat_group.create_group(prop_name)
                        if 'parameters' in prop_data:
                            for k, v in prop_data['parameters'].items():
                                prop_group.attrs[k] = v
                        if 'data' in prop_data:
                            data = np.array(prop_data['data'])
                            prop_group.create_dataset('data', data=data, compression=self.options.compression)
                    else:
                        mat_group.attrs[prop_name] = prop_data

    def _export_parts(self, f: h5py.File, parts: Dict[str, Any]):
        if not parts:
            return

        parts_group = f.create_group('parts')

        for name, part_data in parts.items():
            part_group = parts_group.create_group(name)
            part_group.attrs['name'] = name
            part_group.attrs['type'] = 'PART'

            if isinstance(part_data, dict):
                for key, value in part_data.items():
                    if isinstance(value, str):
                        part_group.attrs[key] = value

    def _export_assemblies(self, f: h5py.File, assemblies: Dict[str, Any]):
        if not assemblies:
            return

        assemblies_group = f.create_group('assemblies')

        for name, asm_data in assemblies.items():
            asm_group = assemblies_group.create_group(name)
            asm_group.attrs['name'] = name

    def _export_steps(self, f: h5py.File, steps: Dict[str, Any]):
        if not steps:
            return

        steps_group = f.create_group('steps')

        for name, step_data in steps.items():
            step_group = steps_group.create_group(name)
            step_group.attrs['name'] = name

    def _export_other(self, f: h5py.File, other: Dict[str, Any]):
        if not other:
            return

        other_group = f.create_group('other')

        for key, value in other.items():
            if isinstance(value, list):
                other_group.attrs[key] = str(value)
            else:
                other_group.attrs[key] = str(value)


class VTKExporter:
    """
    Export mesh data to VTK format (Legacy and XML).
    Supports visualization in ParaView.
    """

    def __init__(self, options: Optional[ExportOptions] = None):
        self.options = options or ExportOptions()

    def export_legacy(self, model: Dict[str, Any], output_path: str):
        """
        Export to VTK Legacy format (.vtk).

        Args:
            model: Parsed model dictionary
            output_path: Output VTK file path
        """
        nodes = model.get('nodes', {})
        elements = model.get('elements', {})

        with open(output_path, 'w') as f:
            f.write("# vtk DataFile Version 3.0\n")
            f.write("Abaqus INP Model Export\n")
            f.write("ASCII\n")
            f.write("DATASET UNSTRUCTURED_GRID\n")

            node_id_to_idx, all_coords = self._collect_all_nodes(nodes)
            f.write(f"POINTS {len(all_coords)} double\n")
            for coord in all_coords:
                f.write(f"{coord[0]:.{self.options.precision}g} {coord[1]:.{self.options.precision}g} {coord[2]:.{self.options.precision}g}\n")

            all_elem_ids, all_conn, cell_types = self._collect_all_elements(elements, node_id_to_idx)
            total_size = sum(len(c) + 1 for c in all_conn)
            f.write(f"CELLS {len(all_conn)} {total_size}\n")
            for conn in all_conn:
                f.write(f"{len(conn)} {' '.join(str(int(n)) for n in conn)}\n")

            f.write(f"CELL_TYPES {len(all_conn)}\n")
            for ct in cell_types:
                f.write(f"{ct}\n")

    def export_xml(self, model: Dict[str, Any], output_path: str):
        # Import here to handle optional dependency
        import h5py
        """
        Export to VTK XML format (.vtu).

        Args:
            model: Parsed model dictionary
            output_path: Output VTK file path
        """
        nodes = model.get('nodes', {})
        elements = model.get('elements', {})

        node_id_to_idx, all_coords = self._collect_all_nodes(nodes)
        all_elem_ids, all_conn, cell_types = self._collect_all_elements(elements, node_id_to_idx)

        with open(output_path, 'w') as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
            f.write('<VTKFile type="UnstructuredGrid" version="0.1" byte_order="LittleEndian">\n')
            f.write('  <UnstructuredGrid>\n')
            f.write(f'    <Piece NumberOfPoints="{len(all_coords)}" NumberOfCells="{len(all_conn)}">\n')

            f.write('      <Points>\n')
            f.write('        <DataArray type="Float64" NumberOfComponents="3" format="ascii">\n')
            for coord in all_coords:
                f.write(f"{coord[0]:.{self.options_precision}g} {coord[1]:.{self.options_precision}g} {coord[2]:.{self.options_precision}g} ")
            f.write('\n        </DataArray>\n')
            f.write('      </Points>\n')

            f.write('      <Cells>\n')
            f.write('        <DataArray type="Int64" Name="connectivity" format="ascii">\n')
            for conn in all_conn:
                f.write(' '.join(str(int(n)) for n in conn) + ' ')
            f.write('\n        </DataArray>\n')
            f.write('        <DataArray type="Int64" Name="offsets" format="ascii">\n')
            offset = 0
            for conn in all_conn:
                offset += len(conn)
                f.write(f"{offset} ")
            f.write('\n        </DataArray>\n')
            f.write('        <DataArray type="Int32" Name="types" format="ascii">\n')
            for ct in cell_types:
                f.write(f"{ct} ")
            f.write('\n        </DataArray>\n')
            f.write('      </Cells>\n')

            f.write('    </Piece>\n')
            f.write('  </UnstructuredGrid>\n')
            f.write('</VTKFile>\n')

    def _collect_all_nodes(self, nodes: Dict[str, Any]) -> Tuple[Dict[tuple, int], np.ndarray]:
        """Collect nodes and create ID to index mapping.
        
        Uses (block_name, node_id) tuple as key to handle overlapping IDs from different parts.
        """
        node_key_to_idx = {}
        all_coords = []

        idx = 0
        for name, node_data in nodes.items():
            if isinstance(node_data, dict):
                if 'ids' in node_data and 'coords' in node_data:
                    for node_id, coord in zip(node_data['ids'], node_data['coords']):
                        node_key_to_idx[(name, int(node_id))] = idx
                        all_coords.append(coord)
                        idx += 1
                elif 'data' in node_data:
                    for row in node_data['data']:
                        if len(row) >= 4:
                            node_id = int(row[0])
                            node_key_to_idx[(name, node_id)] = idx
                            all_coords.append([row[1], row[2], row[3]])
                            idx += 1
            elif isinstance(node_data, list):
                for row in node_data:
                    if len(row) >= 4:
                        node_id = int(row[0])
                        node_key_to_idx[(name, node_id)] = idx
                        all_coords.append([row[1], row[2], row[3]])
                        idx += 1

        if not all_coords:
            return {}, np.array([], dtype=np.float64).reshape(0, 3)

        coords_array = np.array(all_coords, dtype=np.float64)
        return node_key_to_idx, coords_array

    def _collect_all_elements(self, elements: Dict[str, Any], 
                               node_key_to_idx: Dict[tuple, int]) -> Tuple[List, List, List]:
        """Collect elements and convert node IDs to VTK indices.
        
        Uses (block_name, node_id) tuple to match node indexing.
        """
        all_conn = []
        all_elem_ids = []
        cell_types = []

        for name, elem_data in elements.items():
            elem_type = elem_data.get('type', 'UNKNOWN') if isinstance(elem_data, dict) else 'UNKNOWN'
            vtk_cell_type = VTK_CELL_TYPES.get(elem_type.upper(), 9)

            if isinstance(elem_data, dict):
                if 'ids' in elem_data and 'nodes' in elem_data:
                    for elem_id, node_list in zip(elem_data['ids'], elem_data['nodes']):
                        all_elem_ids.append(int(elem_id))
                        # Convert Abaqus node IDs to VTK indices using (block_name, node_id) tuple
                        indices = [node_key_to_idx.get((name, int(n))) for n in node_list]
                        indices = [i for i in indices if i is not None]
                        all_conn.append(indices)
                        cell_types.append(vtk_cell_type)
                elif 'data' in elem_data:
                    for row in elem_data['data']:
                        if len(row) >= 2:
                            all_elem_ids.append(int(row[0]))
                            node_ids = [int(n) for n in row[1:]]
                            indices = [node_key_to_idx.get((name, n)) for n in node_ids]
                            indices = [i for i in indices if i is not None]
                            all_conn.append(indices)
                            cell_types.append(vtk_cell_type)
            elif isinstance(elem_data, list):
                for row in elem_data:
                    if len(row) >= 2:
                        all_elem_ids.append(int(row[0]))
                        node_ids = [int(n) for n in row[1:]]
                        indices = [node_key_to_idx.get((name, n)) for n in node_ids]
                        indices = [i for i in indices if i is not None]
                        all_conn.append(indices)
                        cell_types.append(vtk_cell_type)

        return all_elem_ids, all_conn, cell_types

    @property
    def options_precision(self) -> int:
        return self.options.precision


class ExportSuite:
    """
    Unified export interface for all export formats.
    """

    def __init__(self, options: Optional[ExportOptions] = None):
        self.options = options or ExportOptions()
        self._hdf5_exporter = None
        self._vtk_exporter = None

        if HAS_H5PY:
            self._hdf5_exporter = HDF5Exporter(self.options)
        self._vtk_exporter = VTKExporter(self.options)

    def to_hdf5(self, model: Dict[str, Any], output_path: str):
        """Export model to HDF5 format."""
        if not self._hdf5_exporter:
            raise ImportError("h5py required for HDF5 export")
        self._hdf5_exporter.export(model, output_path)

    def to_vtk_legacy(self, model: Dict[str, Any], output_path: str):
        """Export mesh to VTK Legacy format."""
        self._vtk_exporter.export_legacy(model, output_path)

    def to_vtk_xml(self, model: Dict[str, Any], output_path: str):
        """Export mesh to VTK XML format."""
        self._vtk_exporter.export_xml(model, output_path)

    def to_vtk(self, model: Dict[str, Any], output_path: str, format: str = 'legacy'):
        """
        Export mesh to VTK format.

        Args:
            model: Parsed model dictionary
            output_path: Output file path
            format: 'legacy' or 'xml'
        """
        if format.lower() == 'legacy':
            self.to_vtk_legacy(model, output_path)
        elif format.lower() == 'xml':
            self.to_vtk_xml(model, output_path)
        else:
            raise ValueError(f"Unknown VTK format: {format}")

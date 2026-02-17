"""
Abaqus INP Parser - Streaming Dispatcher Architecture
High-performance parser with O(1) memory complexity using generator pattern.
"""

import os
from typing import Any, Dict, Generator, List, Optional, Tuple
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import warnings


@dataclass
class ParseOptions:
    """Configuration options for the parser."""
    use_numpy: bool = True
    max_workers: int = 4
    include_search_paths: List[str] = field(default_factory=list)
    memory_efficient: bool = False
    strict_mode: bool = False


@dataclass
class InpBlock:
    """
    Lightweight dataclass to hold raw data before processing.
    
    Attributes:
        keyword: The Abaqus keyword (e.g., "NODE", "PART")
        params: Dictionary of key-value pairs (e.g., {"TYPE": "C3D8"})
        data_lines: List of raw strings representing data rows
    """
    keyword: str
    params: Dict[str, str] = field(default_factory=dict)
    data_lines: List[str] = field(default_factory=list)
    start_line: int = 0
    end_line: int = 0


class INIFileCache:
    """Thread-safe cache for pre-loaded file contents."""
    
    def __init__(self, max_workers: int = 4):
        self._cache: Dict[str, str] = {}
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers)

    def preload_files(self, file_paths: List[str], base_dir: str):
        futures = {}
        for path in file_paths:
            full_path = os.path.join(base_dir, path) if not os.path.isabs(path) else path
            if os.path.exists(full_path):
                future = self._executor.submit(self._load_file, full_path)
                futures[path] = future

        for path, future in futures.items():
            try:
                content = future.result()
                with self._lock:
                    self._cache[path] = content
            except Exception as e:
                warnings.warn(f"Failed to preload {path}: {e}")

    def _load_file(self, path: str) -> str:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()

    def get(self, path: str, base_dir: str) -> Optional[str]:
        with self._lock:
            if path in self._cache:
                return self._cache[path]

        full_path = os.path.join(base_dir, path) if not os.path.isabs(path) else path
        if os.path.exists(full_path):
            content = self._load_file(full_path)
            with self._lock:
                self._cache[path] = content
            return content
        return None

    def shutdown(self):
        self._executor.shutdown(wait=True)


# =============================================================================
# Layer 1: Streaming Scanner (Generator)
# =============================================================================

def yield_blocks(file_path: str) -> Generator[InpBlock, None, None]:
    """
    Generator that scans the and yields InpBlock objects.
    
    Memory efficient file line-by-line: O(1) - only holds one block in memory at a time.
    
    Args:
        file_path: Path to the INP file
        
    Yields:
        InpBlock objects representing each keyword block
    """
    current_block: Optional[InpBlock] = None
    line_num = 0
    
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line_num += 1
            line = line.rstrip('\r\n')
            
            # Skip empty lines and comments
            if not line or line.strip() == '' or line.startswith('**'):
                continue
            
            # Check if this is a keyword line (starts with *)
            if line.startswith('*'):
                # Yield previous block if exists
                if current_block is not None:
                    current_block.end_line = line_num - 1
                    yield current_block
                
                # Start new block
                keyword, params = parse_keyword_line(line[1:])  # Remove leading *
                current_block = InpBlock(
                    keyword=keyword,
                    params=params,
                    data_lines=[],
                    start_line=line_num
                )
            else:
                # Data line - append to current block
                if current_block is not None:
                    # Handle line continuation (trailing comma)
                    if line.endswith(','):
                        current_block.data_lines.append(line[:-1])
                    else:
                        current_block.data_lines.append(line)
        
        # Yield last block
        if current_block is not None:
            current_block.end_line = line_num
            yield current_block


def parse_keyword_line(line: str) -> Tuple[str, Dict[str, str]]:
    """
    Parse a keyword line into keyword and parameters.
    
    Args:
        line: The keyword line (without leading *)
        
    Returns:
        Tuple of (keyword_upper, params_dict)
        
    Examples:
        "*NODE" -> ("NODE", {})
        "*Element, type=C3D8, elset=Beam" -> ("ELEMENT", {"TYPE": "C3D8", "ELSET": "Beam"})
    """
    parts = line.split(',')
    keyword = parts[0].strip().upper()
    
    params = {}
    for param in parts[1:]:
        param = param.strip()
        if '=' in param:
            key, value = param.split('=', 1)
            params[key.strip().upper()] = value.strip()
        elif param:
            params[f'PARAM{len(params)}'] = param
    
    return keyword, params


# =============================================================================
# Layer 2 & 3: Dispatcher and Handlers
# =============================================================================

class InpEngine:
    """
    Main engine that dispatches blocks to handler methods.
    
    Uses getattr-based routing to call handler methods.
    Manages context stack for nesting (PART/ASSEMBLY/STEP).
    """
    
    def __init__(self, options: Optional[ParseOptions] = None):
        self.options = options or ParseOptions()
        self._cache = INIFileCache(max_workers=self.options.max_workers)
        
        # Context stack for nesting
        self.stack: List[Dict[str, Any]] = []
        
        # Final model structure
        self.model: Dict[str, Any] = {
            'metadata': {},
            'nodes': {},
            'elements': {},
            'materials': {},
            'parts': {},
            'assemblies': {},
            'steps': {},
            'other': {},
        }
        
        # Track current nset/elset for naming
        self._current_nset = 'default'
        self._current_elset = 'default'
        self._current_part = None
    
    def parse(self, file_path: str, base_dir: Optional[str] = None) -> Dict[str, Any]:
        """Parse an INP file using the streaming scanner."""
        if base_dir is None:
            base_dir = os.path.dirname(os.path.abspath(file_path))
        
        # Scan for *INCLUDE files and preload
        self._preload_includes(file_path, [base_dir] + self.options.include_search_paths)
        
        # Reset state
        self.stack = []
        self.model = {
            'metadata': {},
            'nodes': {},
            'elements': {},
            'materials': {},
            'parts': {},
            'assemblies': {},
            'steps': {},
            'other': {},
        }
        self._current_nset = 'default'
        self._current_elset = 'default'
        self._current_part = None
        
        # Process each block using the scanner
        for block in yield_blocks(file_path):
            self._dispatch(block)
        
        return self.model
    
    def _dispatch(self, block: InpBlock):
        """Route block to appropriate handler method."""
        # Build method name: handle_node, handle_element, handle_part, etc.
        method_name = f"handle_{block.keyword.lower().replace(' ', '_')}"
        
        # Get handler method, use default_handler if not found
        handler = getattr(self, method_name, self.default_handler)
        
        # Call handler with block data
        handler(block.params, block.data_lines, block.keyword)
    
    def default_handler(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Default handler for unknown keywords - stores raw data."""
        self.model['other'].setdefault(keyword, []).append({
            'params': params,
            'data': data_lines
        })
    
    def _preload_includes(self, file_path: str, search_paths: List[str]):
        """Scan for *INCLUDE statements and preload files."""
        include_pattern = include = None  # Would need re.compile here
        # Simplified: just scan for INCLUDE
        pass
    
    # =========================================================================
    # Keyword Handlers
    # =========================================================================
    
    # --- Metadata Handlers ---
    
    def handle_heading(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *HEADING keyword."""
        self.model['metadata']['heading'] = ' '.join(data_lines) if data_lines else ''
    
    def handle_preprint(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *PREPRINT keyword."""
        self.model['metadata']['preprint'] = params
    
    # --- Nset/Elset Trackers ---
    
    def handle_nset(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Track current NSET for node naming."""
        self._current_nset = params.get('NSET', params.get('GENERATE', 'default'))
    
    def handle_elset(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Track current ELSET for element naming."""
        self._current_elset = params.get('ELSET', params.get('GENERATE', 'default'))
    
    # --- Data Block Handlers ---
    
    def handle_node(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *NODE block - process node coordinates."""
        if not data_lines:
            return
        
        # Build name based on context
        if self._current_part:
            name = f"{self._current_part}_{self._current_nset}"
        else:
            name = self._current_nset
        
        if self.options.use_numpy:
            import numpy as np
            
            # Join data lines and parse with NumPy
            text = '\n'.join(data_lines)
            
            # Fast parsing using np.fromstring
            values = np.fromstring(text.replace(',', ' '), sep=' ')
            
            # Reshape: each node has 4 values (id, x, y, z)
            n_nodes = len(values) // 4
            values = values[:n_nodes * 4].reshape(n_nodes, 4)
            
            node_ids = values[:, 0].astype(np.int64)
            coords = values[:, 1:4].astype(np.float64)
            
            self.model['nodes'][name] = {
                'ids': node_ids,
                'coords': coords,
                'params': params
            }
        else:
            # Keep as raw data
            self.model['nodes'][name] = {
                'data': data_lines,
                'params': params
            }
    
    def handle_element(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *ELEMENT block - process element connectivity."""
        if not data_lines:
            return
        
        # Build name based on context
        if self._current_part:
            name = f"{self._current_part}_{self._current_elset}"
        else:
            name = self._current_elset
        
        elem_type = params.get('TYPE', 'UNKNOWN')
        
        if self.options.use_numpy:
            import numpy as np
            
            # Join data lines and parse
            text = '\n'.join(data_lines)
            values = np.fromstring(text.replace(',', ' '), sep=' ')
            
            # Determine number of nodes per element based on type
            nodes_per_elem = self._get_nodes_per_element(elem_type)
            
            if nodes_per_elem is None:
                # Variable - determine from data
                n_values = len(values)
                # First value is element ID, rest are node IDs
                nodes_per_elem = (n_values - 1) % (n_values - 1)
                if nodes_per_elem == 0:
                    nodes_per_elem = 8  # Default to hex
            
            n_elems = len(values) // (nodes_per_elem + 1)
            values = values[:n_elems * (nodes_per_elem + 1)].reshape(n_elems, nodes_per_elem + 1)
            
            element_ids = values[:, 0].astype(np.int64)
            node_ids = values[:, 1:].astype(np.int64)
            
            self.model['elements'][name] = {
                'ids': element_ids,
                'nodes': node_ids,
                'type': elem_type,
                'params': params
            }
        else:
            self.model['elements'][name] = {
                'data': data_lines,
                'type': elem_type,
                'params': params
            }
    
    def _get_nodes_per_element(self, elem_type: str) -> Optional[int]:
        """Get number of nodes per element for known element types."""
        type_map = {
            'S3': 3, 'S4': 4, 'S4R': 4, 'S6': 6, 'S8': 8,
            'C3D4': 4, 'C3D6': 6, 'C3D8': 8, 'C3D8R': 8, 'C3D8I': 8,
            'C3D10': 10, 'C3D15': 15, 'C3D20': 20, 'C3D20R': 20,
            'T3D2': 2, 'T3D3': 3,
        }
        return type_map.get(elem_type.upper())
    
    # --- Material Handlers ---
    
    def handle_material(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *MATERIAL keyword - start new material."""
        mat_name = params.get('NAME', 'default')
        self.model['materials'][mat_name] = {
            'params': params,
            'properties': {}
        }
        # Push to stack
        self.stack.append({
            'type': 'MATERIAL',
            'name': mat_name,
            'data': self.model['materials'][mat_name]
        })
    
    def handle_end_material(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *END MATERIAL - pop from stack."""
        if self.stack and self.stack[-1].get('type') == 'MATERIAL':
            self.stack.pop()
    
    # Material property handlers
    def handle_elastic(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('ELASTIC', params, data_lines)
    
    def handle_plastic(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('PLASTIC', params, data_lines)
    
    def handle_density(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('DENSITY', params, data_lines)
    
    def handle_expansion(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('EXPANSION', params, data_lines)
    
    def handle_conductivity(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('CONDUCTIVITY', params, data_lines)
    
    def handle_hyperelastic(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('HYPERELASTIC', params, data_lines)
    
    def handle_viscoelastic(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('VISCOELASTIC', params, data_lines)
    
    def handle_creep(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        self._add_material_property('CREEP', params, data_lines)
    
    def _add_material_property(self, prop_name: str, params: Dict[str, str], data_lines: List[str]):
        """Add a material property to the current material."""
        # Find current material in stack
        current_material = None
        for item in reversed(self.stack):
            if item.get('type') == 'MATERIAL':
                current_material = item
                break
        
        if current_material:
            mat_data = current_material['data']
            mat_data['properties'][prop_name] = {
                'params': params,
                'data': data_lines
            }
    
    # --- Container Handlers (Part/Assembly/Step) ---
    
    def handle_part(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *PART keyword - start new part."""
        part_name = params.get('NAME', 'default')
        self.model['parts'][part_name] = {
            'params': params,
            'blocks': []
        }
        self._current_part = part_name
        self.stack.append({
            'type': 'PART',
            'name': part_name,
            'data': self.model['parts'][part_name]
        })
    
    def handle_end_part(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *END PART - pop from stack."""
        if self.stack and self.stack[-1].get('type') == 'PART':
            self.stack.pop()
        self._current_part = None
    
    def handle_assembly(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *ASSEMBLY keyword."""
        asm_name = params.get('NAME', 'default')
        self.model['assemblies'][asm_name] = {
            'params': params,
            'instances': {}
        }
        self.stack.append({
            'type': 'ASSEMBLY',
            'name': asm_name,
            'data': self.model['assemblies'][asm_name]
        })
    
    def handle_end_assembly(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *END ASSEMBLY."""
        if self.stack and self.stack[-1].get('type') == 'ASSEMBLY':
            self.stack.pop()
    
    def handle_instance(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *INSTANCE keyword."""
        inst_name = params.get('NAME', 'default')
        part_ref = params.get('PART', '')
        
        # Find current assembly
        for item in reversed(self.stack):
            if item.get('type') == 'ASSEMBLY':
                asm_data = item['data']
                asm_data['instances'][inst_name] = {
                    'part': part_ref,
                    'params': params
                }
                break
    
    def handle_step(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *STEP keyword."""
        step_name = params.get('NAME', f"step_{len(self.model['steps']) + 1}")
        self.model['steps'][step_name] = {
            'params': params,
            'blocks': []
        }
        self.stack.append({
            'type': 'STEP',
            'name': step_name,
            'data': self.model['steps'][step_name]
        })
    
    def handle_end_step(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *END STEP."""
        if self.stack and self.stack[-1].get('type') == 'STEP':
            self.stack.pop()
    
    # --- Other Handlers ---
    
    def handle_include(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *INCLUDE keyword."""
        input_file = params.get('INPUT')
        if input_file:
            self.model['other'].setdefault('includes', []).append({
                'file': input_file,
                'params': params
            })
    
    def handle_solid_section(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *SOLID SECTION."""
        self.model['other'].setdefault('SOLID_SECTION', []).append({
            'params': params,
            'data': data_lines
        })
    
    def handle_surface(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *SURFACE keyword."""
        self.model['other'].setdefault('SURFACE', []).append({
            'params': params,
            'data': data_lines
        })
    
    def handle_boundary(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *BOUNDARY."""
        self.model['other'].setdefault('BOUNDARY', []).append({
            'params': params,
            'data': data_lines
        })
    
    def handle_load(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *LOAD."""
        self.model['other'].setdefault('LOAD', []).append({
            'params': params,
            'data': data_lines
        })
    
    def handle_static(self, params: Dict[str, str], data_lines: List[str], keyword: str):
        """Handle *STATIC."""
        self.model['other'].setdefault('STATIC', []).append({
            'params': params,
            'data': data_lines
        })


# =============================================================================
# Public API
# =============================================================================

class AbaqusParser:
    """
    High-level parser class for Abaqus INP files.
    
    Usage:
        parser = AbaqusParser()
        model = parser.parse('model.inp')
    """
    
    def __init__(self, options: Optional[ParseOptions] = None):
        self.options = options or ParseOptions()
        self._engine = InpEngine(options)
    
    def parse(self, file_path: str, base_dir: Optional[str] = None) -> Dict[str, Any]:
        """Parse an Abaqus INP file."""
        return self._engine.parse(file_path, base_dir)
    
    def parse_string(self, content: str) -> Dict[str, Any]:
        """Parse INP content from a string."""
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', suffix='.inp', delete=False) as f:
            f.write(content)
            temp_path = f.name
        try:
            return self.parse(temp_path)
        finally:
            os.unlink(temp_path)
    
    @property
    def model(self) -> Dict[str, Any]:
        """Access the parsed model."""
        return self._engine.model


class AbaqusParseError(Exception):
    """Exception for parsing errors."""
    pass

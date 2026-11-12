"""Execute the packaged analysis without requiring nbconvert."""
from pathlib import Path
import nbformat
from nbclient import NotebookClient

root = Path(__file__).resolve().parents[1]
path = root / 'notebooks/TIBICEN_Catalogue.ipynb'
notebook = nbformat.read(path, as_version=4)
NotebookClient(notebook, timeout=180, kernel_name='python3',
               resources={'metadata': {'path': str(path.parent)}}).execute()
assert not any(output.output_type == 'error' for cell in notebook.cells
               if cell.cell_type == 'code' for output in cell.outputs)
nbformat.write(notebook, root / 'analysis_outputs/TIBICEN_Catalogue_executed.ipynb')
print('All analysis cells completed.')

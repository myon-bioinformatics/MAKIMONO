"""Mermaid registration: offline pinned manifests for the full and Portfolio-limited scopes."""
import pytest

from makimonolib import mermaid, source_access as source


def test_full_manifest_pins_every_diagram_type():
    record = mermaid.read('full', {})
    assert record['schema'] == 'mermaid-full/1'
    assert record['version'] == '13.0.0' and record['license'] == 'MIT'
    assert len(record['diagrams']) == 34
    assert record['diagram_packages'] == [f'@mermaid-js/diagram-{n}@13.0.0' for n in record['diagrams']]
    assert record['formats'] == ['svg', 'ascii', 'text']


def test_portfolio_esm_is_slim_plus_eight_diagrams_only():
    record = mermaid.read('portfolio-esm', {})
    assert record['schema'] == 'mermaid-portfolio-esm/1'
    assert record['entry_points'] == {'esm': 'mermaid/slim'}
    assert record['diagrams'] == ['flowchart', 'sequence', 'class', 'state',
                                   'er', 'gantt', 'pie', 'mindmap']
    assert len(record['excluded_diagrams']) == 26
    assert not set(record['diagrams']) & set(record['excluded_diagrams'])
    assert record['installed_bytes'] < mermaid.read('full', {})['installed_bytes']


@pytest.mark.parametrize('name,args', [('full', {'x': 1}), ('portfolio-esm', {'diagrams': []})])
def test_readers_take_no_arguments(name, args):
    with pytest.raises(ValueError):
        mermaid.read(name, args)


def test_registry_serves_both_manifests_offline():
    registry = source.default_registry()
    for operation in ('full', 'portfolio-esm'):
        result = registry.invoke('mermaid', operation, {})
        assert result['provider'] == 'mermaid' and result['data']['version'] == '13.0.0'

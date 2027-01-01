"""qpdf registration: offline pinned manifest for structural PDF check/repair."""
import pytest

from makimonolib import qpdf, source_access as source


def test_manifest_pins_12_4_4_and_apache():
    record = qpdf.read('manifest', {})
    assert record['schema'] == 'qpdf-manifest/1'
    assert record['version'] == '12.4.4' and record['license'] == 'Apache-2.0'
    assert 'check' in record['capabilities'] and 'repair-xref' in record['capabilities']
    assert 'render' in record['excluded'] and 'text-extraction' in record['excluded']


def test_untrusted_input_contract_is_explicit():
    record = qpdf.read('manifest', {})
    assert 'preserve-original' in record['untrusted_input']
    assert 'verify-bundled-version>=12.4.4' in record['untrusted_input']
    assert 'surface-warnings' in record['untrusted_input']


def test_reader_takes_no_arguments():
    with pytest.raises(ValueError):
        qpdf.read('manifest', {'file': 'x.pdf'})


def test_registry_serves_manifest_offline():
    result = source.default_registry().invoke('qpdf', 'manifest', {})
    assert result['provider'] == 'qpdf' and result['data']['version'] == '12.4.4'

from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import urllib.error
from unittest.mock import patch

from tiny_loki_forwarder.cli import main


def test_failed_push_retries_batch_without_committing_offsets():
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        source = root / 'example.log'
        source.write_text('one\ntwo\n')
        state = root / 'state.json'
        config = root / 'config.json'
        config.write_text(json.dumps({
            'loki_push_url': 'https://logs.example.test/loki/api/v1/push',
            'state_path': str(state), 'start_at_end': False,
            'sources': [{'labels': {'service': 'example'}, 'include': [str(source)]}],
        }))
        batches = []
        def push(url, events, **kwargs):
            batches.append([event.line for event in events])
            if len(batches) <= 2:
                assert not state.exists(), 'failed batch committed its offset'
                raise urllib.error.URLError('certificate verification failed')
        with patch('tiny_loki_forwarder.cli.push_events', side_effect=push), \
                patch('tiny_loki_forwarder.cli.time.sleep', side_effect=[None, None, StopIteration]), \
                redirect_stderr(io.StringIO()):
            try:
                main([str(config)])
            except StopIteration:
                pass
        assert len(batches) == 3
        assert len(batches[0]) == 2
        assert batches[0] == batches[1] == batches[2], 'retry skipped rejected log lines'
        offsets = json.loads(state.read_text())
        assert list(offsets.values()) == [source.stat().st_size]

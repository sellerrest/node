"""Exercise install/update with fake Docker, without starting a node."""
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as work:
    work = Path(work)
    app, data, bin_dir = work / 'app', work / 'data', work / 'bin'
    bin_dir.mkdir()
    source = (root / 'install.sh').read_text()
    source = source.replace('APP_DIR=/opt/vexus-pg-node', f'APP_DIR={app}')
    source = source.replace('DATA_DIR=/var/lib/vexus-pg-node', f'DATA_DIR={data}')
    source = source.replace('[[ $EUID -eq 0 ]]', 'true')
    source = source.replace('sleep 3', ':')
    script = work / 'install.sh'
    script.write_text(source)
    docker = bin_dir / 'docker'
    docker.write_text('#!/bin/sh\nif [ "$1" = inspect ]; then echo true; fi\nexit 0\n')
    docker.chmod(0o755)
    env = dict(os.environ, PATH=f'{bin_dir}:{os.environ["PATH"]}',
               NODE_IP='203.0.113.10', SERVICE_PORT='62173', FORK_REF='a' * 40)

    def run(command, success=True):
        result = subprocess.run(['bash', str(script), command], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        assert (result.returncode == 0) == success, result.stderr

    run('install')
    before = {p: p.read_bytes() for p in (app / '.env', data / 'certs/ssl_key.pem', data / 'certs/ssl_cert.pem')}
    assert 'sellerrest/pasarguard-node:' + 'a' * 40 in (app / 'docker-compose.yml').read_text()
    assert 'pull_policy: never' in (app / 'docker-compose.yml').read_text()
    assert (app / '.env').stat().st_mode & 0o777 == 0o600
    run('install', success=False)
    env['FORK_REF'] = 'b' * 40
    run('update')
    assert all(p.read_bytes() == value for p, value in before.items())
    assert (app / 'source-commit').read_text().strip() == 'b' * 40
    assert list(app.glob('docker-compose.*.bak.yml'))
    old_compose = (app / 'docker-compose.yml').read_bytes()
    docker.write_text('#!/bin/sh\ncase "$1" in pull|build) exit 1;; esac\nexit 0\n')
    # Fail before any source download or replacement of a working installation.
    curl = bin_dir / 'curl'
    curl.write_text('#!/bin/sh\nexit 1\n')
    curl.chmod(0o755)
    run('update', success=False)
    assert (app / 'docker-compose.yml').read_bytes() == old_compose
print('Installer smoke checks passed: fresh install, duplicate refusal, update preservation, failed update.')

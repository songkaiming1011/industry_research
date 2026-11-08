"""Copy the fixed external ZIP and current instructions into a standalone disk folder."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'docs/协作硬盘交付包_20261108'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.output:
        OUT = (ROOT / args.output).resolve()
        if not OUT.is_relative_to(ROOT / 'docs'):
            raise ValueError('Delivery must stay within the project docs directory')
    if OUT.exists():
        raise FileExistsError('Preserve existing disk deliveries; choose a new version')
    manifest_path = ROOT / 'docs/协作外置资产清单.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    source = ROOT / 'docs/协作完整开发包_20261105_v2/02_原文模型与验证快照.zip'
    if sha(source) != manifest['archive_sha256']:
        raise ValueError('Fixed source archive changed')
    expected = {row['path']: row for row in manifest['files']}
    with zipfile.ZipFile(source) as archive:
        if set(archive.namelist()) != set(expected):
            raise ValueError('ZIP member list differs from the external manifest')
        for info in archive.infolist():
            row = expected[info.filename]
            with archive.open(info) as stream:
                actual = hashlib.file_digest(stream, 'sha256').hexdigest()
            if info.file_size != row['bytes'] or actual != row['sha256']:
                raise ValueError('ZIP member hash differs: ' + info.filename)
    OUT.mkdir()
    copies = [
        (ROOT / 'docs/方向一_硬盘资产交接与首次协作完整指南_20261108.md', '00_首次使用完整指南.md'),
        (source, '01_原文模型与验证快照.zip'),
        (manifest_path, '02_协作外置资产清单.json'),
        (ROOT / 'scripts/check_industry_collaboration.py', '03_首次环境与资产自检.py'),
    ]
    rows = []
    for origin, name in copies:
        destination = OUT / name
        shutil.copyfile(origin, destination)
        if sha(destination) != sha(origin):
            raise ValueError('Disk copy differs: ' + name)
        rows.append({'name': name, 'bytes': destination.stat().st_size, 'sha256': sha(destination)})
    readme = '''# 硬盘交付包：先读

本包只提供行业研究的固定外置资产和首次使用指南，不包含旧源码、虚拟环境或秘密。

1. 先读 `00_首次使用完整指南.md`。
2. 接受GitHub私有仓库邀请，从 `https://github.com/songkaiming1011/industry_research.git` 克隆最新main。
3. 将 `01_原文模型与验证快照.zip` 解压到克隆目录，路径应直接成为 `data/industry/...`。
4. 自行安装64位Python3.11和Git；创建自己的虚拟环境，按仓库行业锁文件安装。安装和Git操作需要网络，本包不是离线软件安装盘。
5. 用仓库的 `scripts/check_industry_collaboration.py` 执行自检及 `--semantic-smoke`，再启动行业工作台。
6. 设置自己的Git署名并完成个人任务分支push检查，再分工开发。不要用旧源码包覆盖clone结果。

`02_协作外置资产清单.json`有116项原文/模型/验证快照/大工作包的逐文件hash。
`03_首次环境与资产自检.py`是制作时检查器副本，备用运行时必须提供 `--project-root`；日常以Git最新版为准。
完整指南列出了账号、环境、配置、数据审核、commit/push/PR/merge和故障排查。

资料/模型只按课程协作范围使用；不因本地可读就公开再分发。本包保持verification身份，不代表增强版或正式行研验收通过。
'''
    readme_path = OUT / 'README_先读.md'
    readme_path.write_text(readme, encoding='utf-8')
    rows.append({'name': readme_path.name, 'bytes': readme_path.stat().st_size, 'sha256': sha(readme_path)})
    result = {
        'asset_version': OUT.name,
        'repository': 'https://github.com/songkaiming1011/industry_research.git',
        'base_commit_before_handoff_changes': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
        'code_rule': 'Clone latest main including check_industry_collaboration.py and both portable configurations; ZIP has no code.',
        'assets': len(expected), 'uncompressed_asset_bytes': sum(row['bytes'] for row in expected.values()),
        'all_zip_members_hash_verified': True, 'copied_files_hash_verified': True,
        'files': rows, 'network_downloads': False, 'cloud_calls': False,
        'not_included': ['Python/Git installers', 'offline wheelhouse', 'virtual environments', 'credentials',
                         'all historical runs', 'all old multifactor datasets', 'unimplemented enhancement models'],
    }
    (OUT / '交付清单.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'delivery_folder': str(OUT), 'assets': len(expected),
                      'archive_bytes': source.stat().st_size, 'uncompressed_asset_bytes': result['uncompressed_asset_bytes'],
                      'files': len(rows) + 1, 'all_zip_members_hash_verified': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()

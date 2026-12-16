#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#
import io
import os
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path

import pytest

from apigateway.utils.archivefile import ArchiveValidationError, TgzArchiveFile, ZipArchiveFile

pytestmark = pytest.mark.no_meta_schema


def _make_temp_files(output_dir, faker):
    os.makedirs(os.path.join(output_dir, "zh"))
    fp = open(os.path.join(output_dir, "zh", "get_user.md"), mode="w")
    fp.write(faker.pystr())
    fp.close()


class TestZipArchiveFile:
    def test_archive(self, faker):
        with tempfile.TemporaryDirectory() as output_dir:
            _make_temp_files(output_dir, faker)
            result = ZipArchiveFile().archive(output_dir, "test.zip", ["zh/get_user.md"])
            assert result == os.path.join(output_dir, "test.zip")

            with zipfile.ZipFile(result, mode="r") as zip_:
                assert zip_.namelist() == ["zh/get_user.md"]

    def test_extractall(self, faker):
        with tempfile.TemporaryDirectory() as output_dir:
            _make_temp_files(output_dir, faker)
            ZipArchiveFile().archive(output_dir, "test.zip", ["zh/get_user.md"])
            shutil.rmtree(os.path.join(output_dir, "zh"))

            result = ZipArchiveFile().extractall(output_dir, open(os.path.join(output_dir, "test.zip"), "rb"))
            assert result == {
                "zh/get_user.md": os.path.join(output_dir, "zh/get_user.md"),
            }
            assert os.path.exists(os.path.join(output_dir, "zh/get_user.md"))

    def test_get_names(self, faker):
        with tempfile.TemporaryDirectory() as output_dir:
            _make_temp_files(output_dir, faker)
            ZipArchiveFile().archive(output_dir, "test.zip", ["zh/get_user.md"])
            shutil.rmtree(os.path.join(output_dir, "zh"))
            result = ZipArchiveFile().get_names(open(os.path.join(output_dir, "test.zip"), "rb"))
            assert result == ["zh/get_user.md"]

    @pytest.mark.parametrize(
        "member_name, relative_path",
        [("../escaped.md", "escaped.md"), ("/absolute.md", "absolute.md"), ("docs/readme.md", "docs/readme.md")],
    )
    def test_extractall_returns_actual_normalized_paths(self, tmp_path, member_name, relative_path):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zip_:
            zip_.writestr(member_name, "documentation")
        destination = tmp_path / "extracted"
        result = ZipArchiveFile().extractall(str(destination), archive)
        assert result == {member_name: str(destination / relative_path)}
        for path in result.values():
            resolved = Path(path).resolve()
            assert resolved.is_relative_to(destination.resolve())
            assert resolved.read_text() == "documentation"


class TestTgzArchiveFile:
    @pytest.mark.parametrize("operation", ["extractall", "get_names"])
    @pytest.mark.parametrize("stored_size, logical_size", [(4096, 1), (4, 4), (0, 0)])
    def test_rejects_sparse_members_before_writing(self, tmp_path, monkeypatch, operation, stored_size, logical_size):
        monkeypatch.setattr("apigateway.utils.archivefile.MAX_ARCHIVE_FILE_SIZE", 5)
        monkeypatch.setattr("apigateway.utils.archivefile.MAX_ARCHIVE_SIZE", 5)
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz", format=tarfile.PAX_FORMAT) as tgz:
            tgz.addfile(tarfile.TarInfo("zh/ordinary.md"))
            member = tarfile.TarInfo("zh/sparse.md")
            member.size = stored_size
            member.pax_headers = {"GNU.sparse.map": f"0,{stored_size}", "GNU.sparse.realsize": str(logical_size)}
            tgz.addfile(member, io.BytesIO(b"x" * stored_size))
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode="r:gz") as tgz:
            member = tgz.getmember("zh/sparse.md")
            assert member.size == logical_size
            assert member.sparse == [(0, stored_size)]

        destination = tmp_path / "extracted"
        with pytest.raises(ArchiveValidationError, match="Archive"):
            if operation == "extractall":
                TgzArchiveFile().extractall(str(destination), archive)
            else:
                TgzArchiveFile().get_names(archive)
        assert not destination.exists()

    def test_archive(self, faker):
        with tempfile.TemporaryDirectory() as output_dir:
            _make_temp_files(output_dir, faker)
            result = TgzArchiveFile().archive(output_dir, "test.tgz", ["zh/get_user.md"])
            assert result == os.path.join(output_dir, "test.tgz")

            with tarfile.open(result, mode="r:gz") as tgz:
                assert tgz.getnames() == ["zh/get_user.md"]

    def test_extractall(self, faker):
        with tempfile.TemporaryDirectory() as output_dir:
            _make_temp_files(output_dir, faker)
            TgzArchiveFile().archive(output_dir, "test.tgz", ["zh/get_user.md"])
            shutil.rmtree(os.path.join(output_dir, "zh"))

            result = TgzArchiveFile().extractall(output_dir, open(os.path.join(output_dir, "test.tgz"), "rb"))
            assert result == {
                "zh/get_user.md": os.path.join(output_dir, "zh/get_user.md"),
            }
            assert os.path.exists(os.path.join(output_dir, "zh/get_user.md"))

    def test_get_names(self, faker):
        with tempfile.TemporaryDirectory() as output_dir:
            _make_temp_files(output_dir, faker)
            TgzArchiveFile().archive(output_dir, "test.tgz", ["zh/get_user.md"])
            shutil.rmtree(os.path.join(output_dir, "zh"))

            result = TgzArchiveFile().get_names(open(os.path.join(output_dir, "test.tgz"), "rb"))
            assert result == ["zh/get_user.md"]

    @pytest.mark.parametrize("member_type", ["traversal", "symlink", "hardlink"])
    def test_rejects_members_escaping_destination(self, tmp_path, member_type):
        archive = io.BytesIO()
        member = tarfile.TarInfo("../escaped.md" if member_type == "traversal" else "link")
        if member_type != "traversal":
            member.type = tarfile.SYMTYPE if member_type == "symlink" else tarfile.LNKTYPE
            member.linkname = "../escaped.md"
        with tarfile.open(fileobj=archive, mode="w:gz") as tgz:
            tgz.addfile(member)
        destination = tmp_path / "extracted"
        with pytest.raises(tarfile.FilterError):
            TgzArchiveFile().extractall(str(destination), archive)
        assert not (tmp_path / "escaped.md").exists()

    def test_absolute_member_is_normalized_inside_destination(self, tmp_path):
        archive = io.BytesIO()
        member = tarfile.TarInfo("/doc.md")
        content = b"documentation"
        member.size = len(content)
        with tarfile.open(fileobj=archive, mode="w:gz") as tgz:
            tgz.addfile(member, io.BytesIO(content))
        destination = tmp_path / "extracted"
        assert TgzArchiveFile().extractall(str(destination), archive) == {"/doc.md": str(destination / "doc.md")}
        assert (destination / "doc.md").read_bytes() == content


@pytest.fixture(params=[ZipArchiveFile, TgzArchiveFile], ids=["zip", "tgz"])
def archive_case(request):
    def build(members):
        archive = io.BytesIO()
        if request.param is ZipArchiveFile:
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zip_:
                for name, content in members:
                    zip_.writestr(name, content)
        else:
            with tarfile.open(fileobj=archive, mode="w:gz") as tgz:
                for name, content in members:
                    item = tarfile.TarInfo(name)
                    if name.endswith("/"):
                        item.type = tarfile.DIRTYPE
                    else:
                        item.size = len(content)
                    tgz.addfile(item, io.BytesIO(content))
        return request.param(), archive

    return build


@pytest.mark.parametrize("operation", ["extractall", "get_names"])
@pytest.mark.parametrize(
    "members, limits",
    [
        ([("zh/ok.md", b"a"), ("zh/large.md", b"12345")], {"MAX_ARCHIVE_FILE_SIZE": 4}),
        ([("zh/one.md", b"123"), ("zh/two.md", b"123")], {"MAX_ARCHIVE_SIZE": 5}),
        ([("zh/one.md", b""), ("zh/two.md", b""), ("zh/three.md", b"")], {"MAX_ARCHIVE_MEMBERS": 2}),
        ([("one/", b""), ("two/", b""), ("three/", b"")], {"MAX_ARCHIVE_MEMBERS": 2}),
        ([("zh/doc.md", b"123"), ("zh/doc.md", b"123")], {"MAX_ARCHIVE_SIZE": 5}),
    ],
    ids=["file-size", "total-size", "members", "directories", "duplicate-members"],
)
def test_archive_rejects_exceeded_limits_before_writing(
    archive_case, tmp_path, monkeypatch, operation, members, limits
):
    for name, value in limits.items():
        monkeypatch.setattr("apigateway.utils.archivefile." + name, value, raising=False)
    extractor, archive = archive_case(members)
    destination = tmp_path / "extracted"
    with pytest.raises(ValueError, match="Archive"):
        if operation == "extractall":
            extractor.extractall(str(destination), archive)
        else:
            extractor.get_names(archive)
    assert not destination.exists()


def test_archive_accepts_exact_limits(archive_case, tmp_path, monkeypatch):
    monkeypatch.setattr("apigateway.utils.archivefile.MAX_ARCHIVE_FILE_SIZE", 3, raising=False)
    monkeypatch.setattr("apigateway.utils.archivefile.MAX_ARCHIVE_SIZE", 5, raising=False)
    monkeypatch.setattr("apigateway.utils.archivefile.MAX_ARCHIVE_MEMBERS", 3, raising=False)
    extractor, archive = archive_case([("zh/", b""), ("zh/one.md", b"123"), ("zh/two.md", b"12")])
    destination = tmp_path / "extracted"
    assert extractor.get_names(archive) == ["zh/one.md", "zh/two.md"]
    assert extractor.extractall(str(destination), archive) == {
        "zh/one.md": str(destination / "zh/one.md"),
        "zh/two.md": str(destination / "zh/two.md"),
    }
    assert (destination / "zh/one.md").read_bytes() == b"123"
    assert (destination / "zh/two.md").read_bytes() == b"12"


def test_archive_accepts_empty_archive(archive_case, tmp_path):
    extractor, archive = archive_case([])
    assert extractor.get_names(archive) == []
    assert extractor.extractall(str(tmp_path / "extracted"), archive) == {}


def test_archive_accepts_12000_members(archive_case):
    names = [f"zh/doc-{index}.md" for index in range(12000)]
    extractor, archive = archive_case((name, b"") for name in names)
    assert extractor.get_names(archive) == names


def test_archive_rejects_more_than_12000_members(archive_case, tmp_path):
    extractor, archive = archive_case((f"zh/doc-{index}.md", b"") for index in range(12001))
    destination = tmp_path / "extracted"
    with pytest.raises(ArchiveValidationError, match="Archive contains too many members"):
        extractor.extractall(str(destination), archive)
    assert not destination.exists()

"""The local, read-only tool scope for the Exercise 08 demo."""

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from deepagents.backends.protocol import PERMISSION_DENIED, DeleteResult, EditResult, FileUploadResponse, WriteResult
from deepagents.middleware.filesystem import FilesystemMiddleware


class ReadOnlySourceBackend(FilesystemBackend):
    """Keep both model calls and middleware writes off the source mounts."""

    def write(self, file_path, content):
        return WriteResult(error=PERMISSION_DENIED)

    def edit(self, file_path, old_string, new_string, replace_all=False):
        return EditResult(error=PERMISSION_DENIED)

    def delete(self, file_path):
        return DeleteResult(error=PERMISSION_DENIED)

    def upload_files(self, files):
        return [FileUploadResponse(path=path, error=PERMISSION_DENIED) for path, _ in files]


def local_source_backend(repo_path, skills_dir):
    return CompositeBackend(
        default=ReadOnlySourceBackend(root_dir=repo_path, virtual_mode=True),
        routes={
            "/skills/": ReadOnlySourceBackend(root_dir=skills_dir, virtual_mode=True),
            "/scratch/": StateBackend(),
        },
        artifacts_root="/scratch/",
    )


def create_review_agent(model, system_prompt, backend):
    return create_deep_agent(
        model=model,
        tools=[],
        backend=backend,
        system_prompt=system_prompt,
        skills=["/skills/"],
        middleware=[FilesystemMiddleware(backend=backend, tools=["ls", "read_file", "glob", "grep"])],
    )

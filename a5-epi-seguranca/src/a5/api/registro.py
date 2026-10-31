"""Registro de artefatos do A5 (substituto do registro de B5, que nao existe).

A `uri` do descritor de `ods.artifact.published` aponta aqui quando A5_REGISTRY_BASE_URL e
`http://<host>:8000/registro`. Quem consome (S1, S2, I9, S3) carrega o conteudo desta URL.
Sem login: e configuracao publicada, como no registro real. So a versao mais recente fica guardada."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from src.a5.db.session import sessao
from src.a5.db.tables import ArtefatoPublicadoRow

router = APIRouter(prefix="/registro", tags=["registro"])


@router.get("/{artifact_id}/{versao}")
def obter_artefato(artifact_id: str, versao: int):
    with sessao() as s:
        r = s.get(ArtefatoPublicadoRow, artifact_id)
        if r is None:
            raise HTTPException(status_code=404, detail="Artefato desconhecido.")
        atual = int(r.artifact_version.rsplit("-", 1)[1])
        if versao != atual:
            raise HTTPException(status_code=410, detail=f"A versao {versao} foi substituida; a vigente e a {atual}.")
        return JSONResponse(r.conteudo, headers={"X-Artifact-Version": r.artifact_version, "X-Artifact-Hash": r.hash_sha256})

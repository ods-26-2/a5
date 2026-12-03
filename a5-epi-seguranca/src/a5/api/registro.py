"""Registro de artefatos do A5 (substituto do registro de B5, que nao existe).

A `uri` do descritor de `ods.artifact.published` aponta aqui quando A5_REGISTRY_BASE_URL e
`http://<host>:8000/registro`. Quem consome (S1, S2, I9, S3) carrega o conteudo desta URL.
Sem login: e configuracao publicada, como no registro real. Cada versao fica guardada (artefatos_versoes) e
continua sendo servida com os mesmos bytes; versoes substituidas antes desse historico existir respondem 410.
O corpo e o JSON canonico do conteudo (chaves ordenadas, sem espacos): o SHA-256 desses bytes e o `hash_sha256`
do descritor anunciado."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from src.a5.db.session import sessao
from src.a5.db.tables import ArtefatoPublicadoRow, ArtefatoVersaoRow
from src.a5.modules.publicacao.service import conteudo_canonico, hash_conteudo

router = APIRouter(prefix="/registro", tags=["registro"])


@router.get("/{artifact_id}/{versao}")
def obter_artefato(artifact_id: str, versao: int):
    with sessao() as s:
        r = s.get(ArtefatoVersaoRow, (artifact_id, versao)) or s.get(ArtefatoPublicadoRow, artifact_id)
        if r is None:
            raise HTTPException(status_code=404, detail="Artefato desconhecido.")
        atual = int(r.artifact_version.rsplit("-", 1)[1])
        if versao != atual:
            if versao > atual:
                raise HTTPException(status_code=404, detail=f"A versao {versao} nao existe; a vigente e a {atual}.")
            raise HTTPException(status_code=410, detail=f"A versao {versao} foi substituida; a vigente e a {atual}.")
        return Response(
            conteudo_canonico(r.conteudo), media_type="application/json",
            headers={"X-Artifact-Version": r.artifact_version, "X-Artifact-Hash": hash_conteudo(r.conteudo)},
        )

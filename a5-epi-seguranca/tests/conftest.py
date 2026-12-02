"""Os testes usam um banco SQLite em memoria (nunca o a5.db de desenvolvimento) e cada teste
comeca sem zonas, politicas, turnos nem artefatos enviados. Usuarios e o catalogo global de EPIs
permanecem, como no inicio da aplicacao."""
import os

os.environ["A5_DATABASE_URL"] = "sqlite://"

import pytest  # noqa: E402

from src.a5.db.session import limpar_dados_de_configuracao  # noqa: E402
from src.a5.integrations.i9_client import get_i9_client  # noqa: E402
from src.a5.integrations.s1_client import get_s1_client  # noqa: E402
from src.a5.integrations.s2_client import get_s2_client  # noqa: E402
from src.a5.integrations.s3_client import get_s3_client  # noqa: E402


@pytest.fixture(autouse=True)
def _dados_limpos():
    limpar_dados_de_configuracao()
    get_s3_client().reiniciar()  # alertas do S3 mock voltam ao inicio
    get_s1_client().publicados.clear()
    get_s2_client().comandos.clear()
    get_s2_client().descritores.clear()
    get_i9_client().publicados.clear()
    from src.a5.modules.publicacao import service as publicacao

    publicacao._rules_confirmada["versao"] = None
    publicacao._rules_falhas.update(n=0, proxima=0.0, versao=None)
    yield

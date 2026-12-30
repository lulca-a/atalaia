import unittest
from datetime import datetime, timedelta, timezone
import tempfile
from pathlib import Path

from consulta.servicos import Formatador


class RecortarDisponibilidadesTests(unittest.TestCase):
    def test_normaliza_nome_sao_luis(self):
        frames = {
            "Radar - São Luis/MA": [
                "2026-12-01 10:00:00",
                "2026-12-01 10:10:00",
            ]
        }

        dados = Formatador.recortar_disponibilidades(frames)

        self.assertIn("Radar - São Luís/MA", dados["2026-12"])
        self.assertNotIn("Radar - São Luis/MA", dados["2026-12"])

    def test_normaliza_santa_teresa_para_estado_correto(self):
        frames = {
            "Radar - Santa Teresa/MG": [
                "2026-12-01 10:00:00",
                "2026-12-01 10:10:00",
            ]
        }

        dados = Formatador.recortar_disponibilidades(frames)

        self.assertIn("Radar - Santa Teresa/ES", dados["2026-12"])
        self.assertNotIn("Radar - Santa Teresa/MG", dados["2026-12"])

    def test_preserva_gap_de_30_minutos(self):
        frames = {
            "Radar Teste": [
                "2026-12-01 10:00:00",
                "2026-12-01 10:10:00",
                "2026-12-01 10:40:00",
                "2026-12-01 10:50:00",
            ]
        }

        dados = Formatador.recortar_disponibilidades(frames)
        periodos = dados["2026-12"]["Radar Teste"]["01"]

        self.assertEqual(
            periodos,
            [
                {
                    "inicio": "2026-12-01 10:00:00",
                    "fim": "2026-12-01 10:50:00",
                    "estado": "disponivel",
                },
            ],
        )

    def test_separa_dias_sem_mesclar_cobertura(self):
        frames = {
            "Radar Teste": [
                "2026-12-01 23:50:00",
                "2026-12-02 00:10:00",
            ]
        }

        dados = Formatador.recortar_disponibilidades(frames)

        self.assertEqual(dados, {})

    def test_classifica_indisponibilidade_e_falha_por_observacao(self):
        frames = {
            "Radar Teste": [
                "2026-12-27 10:57:42",
                "2026-12-27 11:07:42",
            ]
        }
        observacoes = [
            {
                "inicio": "2026-12-27 10:00:00",
                "fim": "2026-12-27 15:00:00",
                "status": "sucesso",
                "disponiveis": ["Radar Teste"],
                "indisponiveis": [],
            },
            {
                "inicio": "2026-12-27 15:00:00",
                "fim": "2026-12-27 20:00:00",
                "status": "sucesso",
                "disponiveis": [],
                "indisponiveis": ["Radar Teste"],
            },
            {
                "inicio": "2026-12-27 20:00:00",
                "fim": "2026-12-27 23:00:00",
                "status": "falha",
                "disponiveis": [],
                "indisponiveis": [],
            },
        ]

        dados = Formatador.recortar_disponibilidades(
            frames,
            observacoes=observacoes,
        )
        periodos = dados["2026-12"]["Radar Teste"]["27"]

        estados = {periodo["estado"] for periodo in periodos}
        self.assertIn("disponivel", estados)
        self.assertIn("indisponivel", estados)

    def test_cria_periodo_indisponivel_sem_frames(self):
        observacoes = [
            {
                "inicio": "2026-12-27 10:00:00",
                "fim": "2026-12-27 15:00:00",
                "status": "sucesso",
                "disponiveis": [],
                "indisponiveis": ["Radar Sem Frames"],
            }
        ]

        dados = Formatador.recortar_disponibilidades(
            {},
            observacoes=observacoes,
        )
        periodos = dados["2026-12"]["Radar Sem Frames"]["27"]

        self.assertEqual(periodos[0]["estado"], "indisponivel")

    def test_corta_indisponibilidade_na_meia_noite(self):
        observacoes = [
            {
                "inicio": "2026-12-27 23:00:00",
                "fim": "2026-12-28 01:00:00",
                "status": "sucesso",
                "disponiveis": [],
                "indisponiveis": ["Radar Sem Frames"],
            }
        ]

        dados = Formatador.recortar_disponibilidades(
            {},
            observacoes=observacoes,
        )

        dia27 = dados["2026-12"]["Radar Sem Frames"]["27"]
        dia28 = dados["2026-12"]["Radar Sem Frames"]["28"]
        self.assertEqual(dia27[0]["fim"], "2026-12-27 23:59:59")
        self.assertEqual(dia28[0]["inicio"], "2026-12-28 00:00:00")

    def test_falhas_ficam_fora_do_json_mensal(self):
        with tempfile.TemporaryDirectory() as diretorio:
            destino = Path(diretorio)
            inicio = datetime(2026, 12, 27, 10, tzinfo=timezone.utc)
            Formatador.registrar_execucao(
                inicio,
                "falha",
                "api",
                destino,
            )

            arquivos = Formatador.salvar_disponibilidades_json(
                {},
                diretorio=destino,
            )

            self.assertEqual(arquivos, [])
            ledger = destino / "falhas.json"
            self.assertTrue(ledger.exists())

    def test_sucesso_remove_falha_do_ledger(self):
        with tempfile.TemporaryDirectory() as diretorio:
            destino = Path(diretorio)
            inicio = datetime(2026, 12, 27, 10, tzinfo=timezone.utc)
            Formatador.registrar_execucao(
                inicio,
                "falha",
                "api",
                destino,
            )
            Formatador.registrar_execucao(
                inicio,
                "sucesso",
                "api",
                destino,
            )

            ledger = destino / "falhas.json"
            self.assertTrue(ledger.exists())
            import json
            dados = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertNotIn("2026-12", dados)


if __name__ == "__main__":
    unittest.main()

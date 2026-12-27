from datetime import datetime, timedelta, timezone
from pprint import pprint
import requests

from radar import Radar
from servicos import Formatador


def main() -> None:
    ontem = datetime.now(timezone.utc).date() - timedelta(days=1)
    frames_por_radar: dict[str, list[str]] = {}
    observacoes: list[dict] = []

    for hora in (0, 5, 10, 15, 20, 23):
        data_hora = datetime(
            ontem.year,
            ontem.month,
            ontem.day,
            hora,
            tzinfo=timezone.utc,
        )
        try:
            consulta = Radar.API(
                data_hora,
                anima=9 if hora == 23 else 15 if hora else None,
            )
        except requests.exceptions.RequestException:
            Formatador.registrar_execucao(data_hora, "falha", "api")
            observacoes.append(
                {
                    "inicio": data_hora.strftime("%Y-%m-%d %H:%M:%S"),
                    "fim": (
                        data_hora + timedelta(hours=1 if hora == 23 else 5)
                    ).strftime("%Y-%m-%d %H:%M:%S"),
                    "status": "falha",
                    "disponiveis": [],
                    "indisponiveis": [],
                }
            )
            print(f"Falha na consulta da hora {hora:02d}Z.")
            continue

        Formatador.atualizar_dicionario(frames_por_radar, consulta.frames)
        status = "sucesso" if consulta.resposta_valida else "falha"
        Formatador.registrar_execucao(data_hora, status, "api")
        observacoes.append(
            {
                "inicio": data_hora.strftime("%Y-%m-%d %H:%M:%S"),
                "fim": (
                    data_hora + timedelta(hours=1 if hora == 23 else 5)
                ).strftime("%Y-%m-%d %H:%M:%S"),
                "status": status,
                "disponiveis": (
                    sorted(consulta.radares_disponiveis)
                    if consulta.resposta_valida
                    else []
                ),
                "indisponiveis": (
                    sorted(consulta.radares_indisponiveis)
                    if consulta.resposta_valida
                    else []
                ),
            }
        )
        print(f"Consulta da hora {hora:02d}Z concluída.")

    Formatador.preencher_janelas_fallback(
        ontem.year,
        ontem.month,
        ontem.day,
        datetime.now(timezone.utc),
        (0, 5, 10, 15, 20, 23),
    )

    indisponibilidades = Formatador.analisar_indisponibilidades(
        frames_por_radar
    )
    print("Indisponibilidades identificadas:")
    pprint(indisponibilidades)

    arquivos = Formatador.salvar_disponibilidades_json(
        frames_por_radar,
        observacoes=observacoes,
    )
    if not arquivos:
        raise RuntimeError("A consulta não retornou frames para salvar.")

    print("Arquivos mensais atualizados:")
    pprint([str(arquivo) for arquivo in arquivos])


if __name__ == "__main__":
    main()

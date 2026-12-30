from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from typing import Any


class Formatador:
    @staticmethod
    def normalizar_nome_radar(nome: Any) -> str:
        """Normaliza nomes conhecidos para evitar páginas duplicadas."""
        if not isinstance(nome, str):
            return ""

        possui_prefixo = bool(re.match(r"^\s*Radar\s*-\s*", nome, flags=re.I))
        texto = re.sub(r"^\s*Radar\s*-\s*", "", nome, flags=re.I).strip()
        chave = (
            texto.lower()
            .replace("ã", "a")
            .replace("á", "a")
            .replace("â", "a")
            .replace("à", "a")
            .replace("õ", "o")
            .replace("ó", "o")
            .replace("ô", "o")
            .replace("í", "i")
            .replace("ú", "u")
            .replace("ç", "c")
        )
        aliases = {
            "santa teresa/mg": "Radar - Santa Teresa/ES",
            "santa tereza/mg": "Radar - Santa Teresa/ES",
            "santa teresa/es": "Radar - Santa Teresa/ES",
            "santa tereza/es": "Radar - Santa Teresa/ES",
            "sao luis/ma": "Radar - São Luís/MA",
            "sao luiz/ma": "Radar - São Luís/MA",
        }
        if chave in aliases:
            return aliases[chave]
        return f"Radar - {texto}" if possui_prefixo else texto

    @staticmethod
    def registrar_execucao(
        data_hora: datetime,
        status: str,
        origem: str = "api",
        diretorio: Path | None = None,
    ) -> Path:
        """Mantém no ledger somente falhas reais ou detectadas por fallback."""
        if diretorio is None:
            diretorio = Path(__file__).resolve().parent.parent / "banco"
        diretorio.mkdir(parents=True, exist_ok=True)
        arquivo = diretorio / "falhas.json"
        dados = {}
        if arquivo.exists():
            with arquivo.open("r", encoding="utf-8") as existente:
                dados = json.load(existente)

        mes = data_hora.strftime("%Y-%m")
        fim = data_hora + (
            timedelta(hours=1)
            if data_hora.hour == 23
            else timedelta(hours=5)
        )
        dados_mes = dados.setdefault(mes, [])
        inicio_texto = data_hora.strftime("%Y-%m-%d %H:%M:%S")
        dados_mes[:] = [
            item
            for item in dados_mes
            if item["inicio"] != inicio_texto
        ]
        if status != "sucesso":
            dados_mes.append(
                {
                    "inicio": inicio_texto,
                    "fim": fim.strftime("%Y-%m-%d %H:%M:%S"),
                    "status": "falha",
                    "origem": origem,
                }
            )
        if not dados_mes:
            dados.pop(mes, None)
        dados_mes.sort(key=lambda item: item["inicio"])

        with arquivo.open("w", encoding="utf-8") as saida:
            json.dump(dados, saida, ensure_ascii=False, indent=2)
            saida.write("\n")
        return arquivo

    @staticmethod
    def preencher_janelas_fallback(
        ano: int,
        mes: int,
        ultimo_dia: int,
        agora: datetime,
        horas: tuple[int, ...],
        diretorio: Path | None = None,
    ) -> Path:
        """Limpa fallbacks futuros e não converte sucesso em falha."""
        if diretorio is None:
            diretorio = Path(__file__).resolve().parent.parent / "banco"
        arquivo = diretorio / "falhas.json"
        dados = {}
        if arquivo.exists():
            with arquivo.open("r", encoding="utf-8") as existente:
                dados = json.load(existente)

        mes_texto = f"{ano:04d}-{mes:02d}"
        dados_mes = dados.setdefault(mes_texto, [])
        dados_mes[:] = [
            item
            for item in dados_mes
            if item.get("origem") != "fallback"
            or datetime.strptime(
                item["inicio"],
                "%Y-%m-%d %H:%M:%S",
            ).replace(tzinfo=timezone.utc) <= agora
        ]
        if dados_mes:
            dados_mes.sort(key=lambda item: item["inicio"])
            dados[mes_texto] = dados_mes
        else:
            dados.pop(mes_texto, None)

        diretorio.mkdir(parents=True, exist_ok=True)
        with arquivo.open("w", encoding="utf-8") as saida:
            json.dump(dados, saida, ensure_ascii=False, indent=2)
            saida.write("\n")
        return arquivo
    @staticmethod
    def parser_API(dados: dict[str, Any]) -> list[dict[str, Any]]:
        """Transforma a resposta da API Redemet em uma lista por radar.

        Cada item da lista representa um radar e contém:
        - nome
        - sigla
        - imagem: todas as imagens disponíveis daquele radar
        - data: todos os horários disponíveis daquele radar
        """
        grupos_horarios = dados.get("data", {}).get("radar", [])
        radares: dict[str, dict[str, Any]] = {}

        for grupo in grupos_horarios:
            for radar in grupo:
                if not isinstance(radar, dict):
                    continue

                sigla = radar.get("localidade") or radar.get("sigla")
                if not sigla:
                    continue

                item = radares.setdefault(
                    sigla,
                    {
                        # "id": radar.get("id"),
                        "nome": Formatador.normalizar_nome_radar(
                            radar.get("nome")
                        ),
                        "sigla": sigla,
                        "imagem": [],
                        "data": [],
                    },
                )

                data_radar = radar.get("data")
                if data_radar and data_radar not in item["data"]:
                    item["data"].append(data_radar)

                imagem = radar.get("path")
                if imagem and imagem not in item["imagem"]:
                    item["imagem"].append(imagem)

        return list(radares.values())

    @staticmethod
    def parser_WEB(response: str) -> list[dict[str, Any]]:
        """Transforma a resposta do site Redemet em uma lista por radar."""
        padrao =re.compile(
        r"carrega_radar\("
        r"400000,\s*"
        r"'(?P<sigla>[^']+)',\s*"
        r"'(?P<imagem>[^']+)',\s*"
        r"-?\d+\.?\d*,\s*"
        r"-?\d+\.?\d*,\s*"
        r"-?\d+\.?\d*,\s*"
        r"-?\d+\.?\d*,\s*"
        r"(?P<lat>-?\d+\.?\d*),\s*"
        r"(?P<long>-?\d+\.?\d*),\s*"
        r"mapaGoogle,\s*"
        r"'Radar de (?P<nome>[^']+)',\s*"
        r"'.*?(?P<data>\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2})'"
    )
        radares = []
        
        for m in padrao.finditer(response.text):
            radares.append({
                "nome": Formatador.normalizar_nome_radar(m.group("nome")),
                "sigla": m.group("sigla"),
                "imagem": m.group("imagem"),
                # "lat": float(m.group("lat")),
                # "lon": float(m.group("long")),
                "data": str(datetime.strptime(
                    m.group("data"),
                    "%d/%m/%Y %H:%M"
                ))
            })
        return radares

    @staticmethod
    def analisar_indisponibilidades(
        online: dict[str, list[str]],
    ) -> dict[str, list[str]]:
        formato = "%Y-%m-%d %H:%M:%S"
        resultado = {}

        for nome, animas in online.items():
            horarios = sorted(
                datetime.strptime(anima, formato)
                for anima in animas
            )
            intervalos = []

            for inicio, fim in zip(horarios, horarios[1:]):
                if fim - inicio > timedelta(hours=1):
                    intervalos.append(
                        f"indisponivel entre "
                        f"({inicio.strftime(formato)} - {fim.strftime(formato)})"
                    )

            resultado[nome] = intervalos

        return resultado
    
    @staticmethod
    def atualizar_dicionario(dicionario,
                             itens ) -> None: 
        for i,j in itens.items():
            dicionario.setdefault(i,list()).extend(j)

    @staticmethod
    def recortar_disponibilidades(
        frames: dict[str, list[str]],
        delta: timedelta = timedelta(hours=1),
        observacoes: list[dict[str, Any]] | None = None,
    ) -> dict[str, dict[str, dict[str, list[dict[str, str]]]]]:
        """Agrupa os períodos disponíveis por mês, radar e dia.

        Frames consecutivos formam disponibilidade. Gaps entre frames formam
        indisponibilidade. Uma consulta válida registra indisponibilidade para
        os radares conhecidos ausentes do retorno da API. Uma janela de consulta
        que falhou não recebe estado no banco, permitindo ao frontend inferir
        cinza para cobertura não contabilizada.
        """
        formato = "%Y-%m-%d %H:%M:%S"
        disponibilidades: dict[
            str, dict[str, dict[str, list[dict[str, str]]]]
        ] = {}

        frames_normalizados: dict[str, list[str]] = {}
        for radar, horarios in frames.items():
            nome = Formatador.normalizar_nome_radar(radar)
            if nome:
                frames_normalizados.setdefault(nome, []).extend(horarios)

        radares_observados = set(frames_normalizados)
        if observacoes:
            for observacao in observacoes:
                radares_observados.update(
                    nome
                    for nome in (
                        Formatador.normalizar_nome_radar(radar)
                        for radar in observacao.get("disponiveis", [])
                    )
                    if nome
                )
                radares_observados.update(
                    nome
                    for nome in (
                        Formatador.normalizar_nome_radar(radar)
                        for radar in observacao.get("indisponiveis", [])
                    )
                    if nome
                )

        for radar in radares_observados:
            frames_radar = frames_normalizados.get(radar, [])
            horarios = sorted(
                {
                    datetime.strptime(frame, formato)
                    for frame in frames_radar
                }
            )

            periodos_disponiveis: list[tuple[datetime, datetime]] = []
            periodos_indisponiveis: list[tuple[datetime, datetime]] = []
            if horarios:
                inicio_periodo = horarios[0]
                ultimo_frame = horarios[0]

                for horario in horarios[1:]:
                    if (
                        horario.date() != ultimo_frame.date()
                        or horario - ultimo_frame > delta
                    ):
                        periodos_disponiveis.append((inicio_periodo, ultimo_frame))
                        inicio_periodo = horario
                    ultimo_frame = horario

                periodos_disponiveis.append((inicio_periodo, ultimo_frame))

            def adicionar_periodo(
                inicio: datetime,
                fim: datetime,
                estado: str,
            ) -> None:
                if fim <= inicio:
                    return
                cursor = inicio
                while cursor < fim:
                    fim_cursor = datetime.combine(
                        cursor.date() + timedelta(days=1),
                        datetime.min.time(),
                    )
                    fim_parte = min(fim, fim_cursor)
                    if fim_parte == fim_cursor and fim_parte > cursor:
                        fim_parte -= timedelta(seconds=1)
                    if fim_parte <= cursor:
                        break
                    mes = cursor.strftime("%Y-%m")
                    dia = cursor.strftime("%d")
                    periodos_do_dia = (
                        disponibilidades
                        .setdefault(mes, {})
                        .setdefault(radar, {})
                        .setdefault(dia, [])
                    )
                    periodos_do_dia.append(
                        {
                            "inicio": cursor.strftime(formato),
                            "fim": fim_parte.strftime(formato),
                            "estado": estado,
                        }
                    )
                    cursor = (
                        fim_cursor
                        if fim >= fim_cursor
                        else fim
                    )

            for inicio, fim in periodos_disponiveis:
                adicionar_periodo(inicio, fim, "disponivel")
            for inicio, fim in periodos_indisponiveis:
                adicionar_periodo(inicio, fim, "indisponivel")

            if observacoes:
                for observacao in observacoes:
                    if observacao.get("status") != "sucesso":
                        continue
                    indisponiveis = {
                        Formatador.normalizar_nome_radar(nome)
                        for nome in observacao.get("indisponiveis", [])
                    }
                    if radar in indisponiveis:
                        adicionar_periodo(
                            datetime.strptime(
                                observacao["inicio"],
                                formato,
                            ),
                            datetime.strptime(
                                observacao["fim"],
                                formato,
                            ),
                            "indisponivel",
                        )

            for mes, dados_mes in disponibilidades.items():
                dias = dados_mes.get(radar, {})
                for dia, periodos in dias.items():
                    periodos.sort(
                        key=lambda periodo: datetime.strptime(
                            periodo["inicio"], formato
                        )
                    )
                    disponiveis = [
                        periodo
                        for periodo in periodos
                        if periodo["estado"] == "disponivel"
                    ]
                    periodos[:] = [
                        periodo
                        for periodo in periodos
                        if periodo["estado"] == "disponivel"
                        or not any(
                            datetime.strptime(periodo["inicio"], formato)
                            < datetime.strptime(disponivel["fim"], formato)
                            and datetime.strptime(periodo["fim"], formato)
                            > datetime.strptime(disponivel["inicio"], formato)
                            for disponivel in disponiveis
                        )
                    ]

        return disponibilidades

    @staticmethod
    def salvar_disponibilidades_json(
        frames: dict[str, list[str]],
        diretorio: Path | None = None,
        delta: timedelta = timedelta(hours=1),
        observacoes: list[dict[str, Any]] | None = None,
    ) -> list[Path]:
        """Atualiza os arquivos mensais de disponibilidade sem perder histórico."""
        if diretorio is None:
            diretorio = Path(__file__).resolve().parent.parent / "banco"

        disponibilidades = Formatador.recortar_disponibilidades(
            frames,
            delta,
            observacoes,
        )
        if not disponibilidades:
            return []

        diretorio.mkdir(parents=True, exist_ok=True)
        arquivos_salvos = []
        formato = "%Y-%m-%d %H:%M:%S"

        for mes, dados_mes in disponibilidades.items():
            arquivo = diretorio / f"{mes}.json"
            if arquivo.exists():
                with arquivo.open("r", encoding="utf-8") as json_existente:
                    dados_existentes = json.load(json_existente)
                dados_mes_existentes = dados_existentes.get(mes, {})
            else:
                dados_mes_existentes = {}

            dados_mes_normalizados: dict[str, dict[str, list[dict[str, str]]]] = {}
            for radar, dias in dados_mes_existentes.items():
                radar_normalizado = Formatador.normalizar_nome_radar(radar)
                if not radar_normalizado:
                    continue
                dias_normalizados = dados_mes_normalizados.setdefault(
                    radar_normalizado,
                    {},
                )
                for dia, periodos in dias.items():
                    dias_normalizados.setdefault(dia, []).extend(periodos)
            dados_mes_existentes = dados_mes_normalizados

            for radar, dias in dados_mes.items():
                dias_existentes = (
                    dados_mes_existentes
                    .setdefault(radar, {})
                )
                for dia, periodos in dias.items():
                    todos_periodos = dias_existentes.setdefault(dia, []) + periodos
                    todos_periodos.sort(
                        key=lambda periodo: datetime.strptime(
                            periodo["inicio"], formato
                        )
                    )

                    periodos_mesclados: list[dict[str, str]] = []
                    for periodo in todos_periodos:
                        inicio = datetime.strptime(periodo["inicio"], formato)
                        fim = datetime.strptime(periodo["fim"], formato)
                        estado = periodo.get("estado", "disponivel")
                        if not periodos_mesclados:
                            periodos_mesclados.append(
                                {
                                    "inicio": inicio.strftime(formato),
                                    "fim": fim.strftime(formato),
                                    "estado": estado,
                                }
                            )
                            continue

                        ultimo = periodos_mesclados[-1]
                        fim_ultimo = datetime.strptime(ultimo["fim"], formato)
                        if (
                            inicio <= fim_ultimo
                            and ultimo["estado"] == estado
                        ):
                            ultimo["fim"] = max(fim_ultimo, fim).strftime(formato)
                        else:
                            periodos_mesclados.append(
                                {
                                    "inicio": inicio.strftime(formato),
                                    "fim": fim.strftime(formato),
                                    "estado": estado,
                                }
                            )

                    dias_existentes[dia] = periodos_mesclados

            with arquivo.open("w", encoding="utf-8") as json_saida:
                json.dump(
                    {mes: dados_mes_existentes},
                    json_saida,
                    ensure_ascii=False,
                    indent=2,
                )
                json_saida.write("\n")
            arquivos_salvos.append(arquivo)

        return arquivos_salvos

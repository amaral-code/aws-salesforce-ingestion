def versao_atual(linhas):
    """O que a silver fará: maior SystemModstamp por Id; no empate, a extração mais nova."""
    fica = {}
    for x in sorted(linhas, key=lambda x: (x["SystemModstamp"], x["_extraido_em"])):
        fica[x["Id"]] = x
    return fica

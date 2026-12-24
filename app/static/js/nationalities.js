// O SIBA não tem uma lista própria de nacionalidades: usa os códigos dos países.
// Os hóspedes portugueses não são comunicados, por isso Portugal só fica de fora
// aqui; continua a ser válido como país de residência e país emissor.
window.SIBA_NATIONALITIES = window.SIBA_COUNTRIES.filter(({ code }) => code !== "PRT");

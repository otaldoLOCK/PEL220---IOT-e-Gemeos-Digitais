// Teste do modelo de dados (Aula 6, seção 6.7), na aba Tests de um GET /v2/entities/<id> normalizado.
// Acrescenta: todo atributo Number tem o metadado unitCode.
pm.test("Status 200 OK", () => pm.response.to.have.status(200));
const e = pm.response.json();
pm.test("id em URN com o tipo", () => pm.expect(e.id).to.match(new RegExp("^urn:ngsi-ld:" + e.type + ":")));
const regras = {
    Number: v => typeof v === "number",
    Boolean: v => typeof v === "boolean",
    Text: v => typeof v === "string",
    DateTime: v => !isNaN(Date.parse(v)),
    Relationship: v => /^urn:ngsi-ld:[A-Z][A-Za-z]+:/.test(v),
};
Object.entries(e).filter(([k]) => !["id", "type"].includes(k)).forEach(([nome, a]) => {
    if (!regras[a.type]) return;
    pm.test(`${nome}: value coerente com o type ${a.type}`, () => pm.expect(regras[a.type](a.value), JSON.stringify(a.value)).to.be.true);
    if (a.type === "Number") pm.test(`${nome}: tem unitCode`, () => pm.expect(a.metadata && a.metadata.unitCode).to.exist);
});
pm.test("pertence à estufa (refEnclosure)", () => {
    if (e.type === "Enclosure") return;
    pm.expect(e.refEnclosure && e.refEnclosure.value).to.eql("urn:ngsi-ld:Enclosure:001");
});

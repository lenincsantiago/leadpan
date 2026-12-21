import unittest

from leadpan.findings import (Known, all_keys, bairro_from_address, cid_from_maps_url, finding_to_lead,
                              known_places, lead_keys)

F = {"place_id": "PID-1", "cid": "111", "name": "Agência Falsa Um", "phone": "(00) 90000-1001",
     "email": "um@exemplo.invalid", "website": "https://um.exemplo.invalid", "category": "Agência de viagens",
     "address": "Rua Falsa, 10 - Centro, Cidade Falsa - XX", "rating": 4.8, "reviews": 120,
     "mapsUrl": "https://www.google.com/maps?cid=111", "lat": -27.1, "lng": -48.1, "socials": {}}
SEARCH = {"id": 3, "text": "agências de viagens", "city": "Cidade Falsa"}


class FindingsTest(unittest.TestCase):
    def test_finding_to_lead_mapping_with_site(self):
        l = finding_to_lead(F, SEARCH, "lead_x")
        self.assertEqual((l["id"], l["name"], l["niche"], l["phone"], l["email"]), ("lead_x", "Agência Falsa Um", "Agência de viagens", "(00) 90000-1001", "um@exemplo.invalid"))
        self.assertEqual((l["website"], l["googleRating"], l["googleReviews"], l["mapsUrl"]), ("https://um.exemplo.invalid", 4.8, 120, "https://www.google.com/maps?cid=111"))
        self.assertEqual((l["siteStatus"], l["status"], l["temperature"], l["tags"]), ("TEM_SITE", "suspect", "FRIO", []))
        self.assertEqual(l["bairro"], "Centro")
        self.assertIn("Endereço: Rua Falsa, 10 - Centro, Cidade Falsa - XX", l["notes"])
        self.assertEqual((l["placeId"], l["cid"]), ("PID-1", "111"))
        h = l["history"]
        self.assertEqual((len(h), h[0]["type"]), (1, "Outro"))
        self.assertEqual(h[0]["text"], "Achado em busca: agências de viagens em Cidade Falsa")
        for k in ("value", "proposalValue", "followUpDate", "nextAction", "extra"):
            self.assertEqual(l[k], "")

    def test_finding_to_lead_uses_given_status(self):
        l = finding_to_lead({"name": "Falso"}, {"text": "x", "city": "y"}, "lead_1", status="triagem")
        self.assertEqual(l["status"], "triagem")

    def test_finding_to_lead_without_site_or_phone(self):
        f = dict(F, website="", phone="", email="", rating="", reviews="", address="Rua Quatro, 4", cid="", place_id="")
        l = finding_to_lead(f, SEARCH, "lead_y")
        self.assertEqual((l["siteStatus"], l["phone"], l["googleRating"], l["googleReviews"], l["bairro"]), ("SEM_SITE", "", "", "", ""))
        self.assertEqual((l["placeId"], l["cid"]), ("", ""))

    def test_bairro_from_address_cases(self):
        self.assertEqual(bairro_from_address("Av. Teste, 20 - Bairro Dois, Cidade Falsa - XX"), "Bairro Dois")
        self.assertEqual(bairro_from_address("Rua Cinco, 5\nBloco B - Centro, Cidade Falsa - XX"), "Centro")
        self.assertEqual(bairro_from_address("Rua Três, 3"), "")
        self.assertEqual(bairro_from_address("Cidade Falsa - XX"), "")
        self.assertEqual(bairro_from_address(""), "")

    def test_cid_from_maps_url(self):
        self.assertEqual(cid_from_maps_url("https://www.google.com/maps?cid=1234567890123456789"), "1234567890123456789")
        self.assertEqual(cid_from_maps_url("https://maps.google.com/?q=x&cid=55"), "55")
        self.assertIsNone(cid_from_maps_url("https://www.google.com/maps/place/x"))
        self.assertIsNone(cid_from_maps_url(""))

    def test_lead_keys_uses_placeid_cid_and_phone(self):
        lead = {"name": "Empresa Antiga", "phone": "(00) 90000-1001", "mapsUrl": "https://www.google.com/maps?cid=999", "placeId": "", "bairro": ""}
        ks = lead_keys(lead)
        self.assertIn("c:999", ks)
        self.assertIn("t:00900001001", ks)
        self.assertNotIn("n:empresa antiga|", ks)       # nome sem endereco nao entra (daria falso duplicado)
        self.assertIn("p:Z", lead_keys(dict(lead, placeId="Z")))

    def test_all_keys_includes_name_address_only_with_address(self):
        self.assertIn("n:agencia falsa um|rua falsa 10 centro cidade falsa xx", all_keys(F))
        self.assertFalse([k for k in all_keys(dict(F, address="")) if k.startswith("n:")])

    def test_known_places_rows(self):
        leads = [{"name": "Empresa Antiga", "phone": "(00) 90000-2002", "website": "https://a.invalid", "bairro": "Centro",
                  "mapsUrl": "https://www.google.com/maps?cid=999", "placeId": ""}]
        rows = known_places(leads, [F])
        self.assertEqual(len(rows), 2)
        r = {x["title"]: x for x in rows}
        self.assertEqual(r["Empresa Antiga"]["cid"], "999")
        self.assertEqual(r["Empresa Antiga"]["phone"], "(00) 90000-2002")
        self.assertEqual((r["Agência Falsa Um"]["place_id"], r["Agência Falsa Um"]["address"]), ("PID-1", F["address"]))
        for x in rows:
            self.assertEqual(set(x), {"title", "phone", "website", "address", "place_id", "cid"})


    def test_known_branches_with_same_phone_but_different_place_ids_are_different(self):
        k = Known()
        a = {"place_id": "P1", "cid": "", "phone": "(00) 90000-1001", "name": "Rede Falsa", "address": "Rua A, 1"}
        b = dict(a, place_id="P2", address="Rua B, 2")
        self.assertNotIn(a, k)
        k.add(a)
        self.assertIn(a, k)
        self.assertNotIn(b, k)                               # outra filial, mesmo 0800
        self.assertIn(dict(a, phone=""), k)                  # mesmo place_id, sem telefone
        self.assertNotIn(dict(b, place_id="P3", phone="(00) 90000-2222", address="Rua C, 3"), k)

    def test_known_weak_keys_apply_when_a_side_has_no_place_id(self):
        k = Known()
        k.add({"place_id": "P1", "cid": "", "phone": "(00) 90000-1001", "name": "Rede Falsa", "address": ""})
        self.assertIn({"place_id": "", "cid": "", "phone": "(00) 90000-1001", "name": "Outro nome", "address": ""}, k)
        k2 = Known()
        k2.add({"place_id": "", "cid": "", "phone": "(00) 90000-1001", "name": "Sem Id", "address": ""})
        self.assertIn({"place_id": "P9", "cid": "", "phone": "(00) 90000-1001", "name": "Com Id", "address": ""}, k2)

    def test_known_cid_is_strong_too_and_leads_register(self):
        k = Known()
        k.add_lead({"name": "Empresa Antiga", "phone": "(00) 90000-3333", "mapsUrl": "https://www.google.com/maps?cid=999", "bairro": ""})
        self.assertIn({"place_id": "X", "cid": "999", "phone": "", "name": "Qualquer", "address": ""}, k)
        self.assertNotIn({"place_id": "X", "cid": "111", "phone": "(00) 90000-3333", "name": "Outro", "address": ""}, k)


if __name__ == "__main__":
    unittest.main()

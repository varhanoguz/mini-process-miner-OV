import unittest
from io import BytesIO
from xml.etree import ElementTree

import pandas as pd

from mining import ACT, CASE, TIME, cases, connections, demo, filter_events, grouped, prepare, read_log
from graphs import discover, observed


class MiningTest(unittest.TestCase):
    def setUp(self):
        self.raw = pd.DataFrame([
            ["01", "C", "03.04.2026 12:00", "M"],
            ["01", "A", "03.04.2026 09:00", "M"],
            ["02", "A", "03.04.2026 09:00", "N"],
            ["01", "B", "03.04.2026 10:00", "M"],
            ["02", "C", "03.04.2026 09:00", "N"],
            ["03", "A", "?", "N"],
        ], columns=["ID", "Adım", "Tarih", "Birim"])
        self.mapping = self.raw.columns[:3].tolist()
        self.log, _ = prepare(self.raw, self.mapping)

    def test_csv_excel(self):
        stream = BytesIO()
        with pd.ExcelWriter(stream, engine="openpyxl") as writer:
            self.raw.head(1).to_excel(writer, sheet_name="A", index=False)
            self.raw.to_excel(writer, sheet_name="B", index=False)
        for data in [read_log(stream.getvalue(), "B")] + [
            read_log(self.raw.to_csv(index=False, sep=sep).encode("cp1254")) for sep in ",;\t|"
        ]:
            pd.testing.assert_frame_equal(prepare(data, self.mapping)[0], self.log)

    def test_dates(self):
        self.assertEqual(len(self.log), 5)
        self.assertEqual(self.log[TIME].iloc[0].month, 4)
        self.assertEqual(prepare(self.raw, self.mapping, False)[0][TIME].iloc[0].month, 3)
        self.raw["Tarih"] = [45292.5, pd.Timestamp("2024-01-01"), "2024-01-01T10:00+02:00",
                             "2024-01-01 04:00", "2024-01-01 09:00", ""]
        log, _ = prepare(self.raw, self.mapping)
        self.assertEqual(log[TIME].dt.hour.tolist(), [0, 4, 12, 8, 9])

    def test_invalid(self):
        for csv in [b"id,id,date\n1,2,3", b"id,a,date\n1,2,3,4"]:
            with self.assertRaises(ValueError):
                read_log(csv)
        with self.assertRaises(ValueError):
            prepare(self.raw, ["ID"]*3)

    def test_statistics(self):
        self.assertEqual(cases(self.log).path.tolist(), [("A", "B", "C"), ("A", "C")])
        self.assertEqual(connections(self.log)["count"].sum(), 3)
        self.assertEqual(grouped(self.log, "dim3").loc["M"].tolist(), [3, 1, 10800])
        self.assertEqual(len(filter_events(self.log, attributes={"dim3":["N"]})), 2)
        self.assertEqual(len(filter_events(self.log, minimum=2)), 4)
        self.assertEqual(len(filter_events(self.log, exclude_cases=["B"])), 2)
        path = connections(filter_events(self.log, exclude_events=["B"]))
        self.assertEqual(path.iloc[0].tolist(), ["A", "C", 2, 2, 5400, 5400, 10800])
        self.assertTrue(connections(filter_events(self.log, include=["A"])).empty)

    def test_models(self):
        log, _ = prepare(demo(), [CASE, ACT, TIME])
        for sample in [log, log.head(1), log.assign(activity="<A&B>")]:
            for mode in ["DFG", "Frequency", "Performance", "BPMN", "Petri Net", "Process Tree"]:
                with self.subTest(mode=mode, rows=len(sample)):
                    graph = (observed(sample, connections(sample), mode, "median", "LR")
                             if mode in ["DFG", "Frequency", "Performance"]
                             else discover(sample, mode, "LR"))
                    svg = ElementTree.fromstring(graph.pipe(format="svg"))
                    self.assertIn(sample[ACT].iloc[0], "".join(svg.itertext()))


if __name__ == "__main__":
    unittest.main()

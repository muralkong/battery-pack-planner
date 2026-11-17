import unittest
from app import Design, plan


class PlannerTests(unittest.TestCase):
    def test_reference_energy_runtime(self):
        r=plan(Design(series=4,parallel=1))['selected']
        self.assertAlmostEqual(r['nominal_energy_wh'],384)
        self.assertAlmostEqual(r['usable_output_energy_wh'],291.84)
        self.assertAlmostEqual(r['expected_runtime_h'],14.592)
        self.assertTrue(r['meets_all_constraints'])

    def test_energy_drives_parallel(self):
        r=plan(Design(target_hours=30))
        self.assertEqual(r['selected']['parallel'],3)
        self.assertTrue(r['selected']['meets_all_constraints'])

    def test_current_can_drive_parallel(self):
        r=plan(Design(load_w=400,target_hours=.1,cell_max_discharge_a=5))
        self.assertEqual(r['parallel_required_by_energy'],1)
        self.assertEqual(r['parallel_required_by_current'],9)
        self.assertEqual(r['selected']['parallel'],9)

    def test_explicit_undersized_pack_flagged(self):
        r=plan(Design(target_hours=30,parallel=1))['selected']
        self.assertFalse(r['energy_sufficient'])
        self.assertFalse(r['meets_all_constraints'])

    def test_full_voltage_range_is_checked(self):
        self.assertFalse(plan(Design(series=5,parallel=1))['selected']['voltage_compatible'])
        with self.assertRaises(ValueError):
            plan(Design(system_min_v=11,system_max_v=13))

    def test_invalid_design_rejected(self):
        for update in [dict(load_w=0),dict(usable_dod=1.2),dict(output_efficiency=float('nan')),dict(parallel=1.2),dict(series=True),dict(design_margin=.9)]:
            with self.subTest(update=update),self.assertRaises(ValueError): plan(Design(**update))

    def test_margin_applies_to_requirement(self):
        r=plan(Design(target_hours=12,design_margin=1.5))['selected']
        self.assertEqual(r['parallel'],2)
        self.assertAlmostEqual(r['required_output_energy_wh'],360)


if __name__=='__main__': unittest.main()

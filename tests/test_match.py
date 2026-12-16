import unittest

from radar.match import evaluate, level_of


def ev(title, location="Bengaluru, India", workplace=""):
    return evaluate({"id": "1", "title": title, "url": "", "location": location,
                     "workplace": workplace, "posted_at": ""})


class Role(unittest.TestCase):
    def test_wanted_titles(self):
        for t in ["Senior Product Designer", "Sr. Product Designer", "Lead Product Designer",
                  "Staff Product Designer", "Senior UX Designer", "Senior UI/UX Designer",
                  "Product Designer III", "Product Designer", "Principal Product Designer",
                  "Senior Designer, Growth", "Product Design Lead", "Senior Interaction Designer",
                  "Design Lead - Payments", "Product Designer II", "Product Design Manager",
                  "product design", "Senior Product Design"]:
            self.assertIsNotNone(ev(t), t)

    def test_unwanted_titles(self):
        for t in ["Product Design Intern", "Junior Product Designer", "Associate Product Designer",
                  "Graphic Designer", "Senior Motion Designer", "Physical Design Engineer",
                  "ASIC Design Engineer", "Senior Software Engineer", "Head of Design",
                  "Director, Product Design", "Senior Product Manager", "Instructional Designer",
                  "Senior Game Designer", "Solution Designer",
                  "Senior Designer (Brand and Marketing)", "Senior UX Researcher", "Product Design Recruiter",
                  "Product Design Engineer"]:
            self.assertIsNone(ev(t), t)

    def test_levels(self):
        self.assertEqual(level_of("Senior Product Designer"), "senior")
        self.assertEqual(level_of("Product Designer III"), "senior")
        self.assertEqual(level_of("Product Designer II"), "mid")
        self.assertEqual(level_of("Staff Product Designer"), "staff")
        self.assertEqual(level_of("Lead Product Designer"), "lead")
        self.assertEqual(level_of("Product Designer"), "unspecified")


class Location(unittest.TestCase):
    def test_bangalore(self):
        for loc in ["Bengaluru, Karnataka, India", "Bangalore", "BLR - Hybrid", "India - Bangalore"]:
            j = ev("Senior Product Designer", loc)
            self.assertEqual(j and j["region"], "bangalore", loc)

    def test_hybrid_detected_from_text(self):
        self.assertEqual(ev("Senior Product Designer", "Bengaluru (Hybrid)")["workplace"], "hybrid")
        self.assertEqual(ev("Senior Product Designer", "Bengaluru", "onsite")["workplace"], "onsite")

    def test_remote_ok(self):
        for loc, wp in [("Remote - India", ""), ("Remote", ""), ("India", "remote"),
                        ("Remote, APAC", ""), ("Anywhere in the world", ""),
                        ("Remote (Worldwide)", ""), ("Remote - Pune", ""),
                        ("Home Based - APAC", "")]:
            j = ev("Senior Product Designer", loc, wp)
            self.assertEqual(j and j["region"], "remote", loc)

    def test_remote_elsewhere_rejected(self):
        for loc in ["Remote - US", "Remote, United States", "Remote (EMEA)", "Remote - Canada",
                    "Remote, UK", "Remote - Brazil", "Remote - Poland", "Remote, Berlin"]:
            self.assertIsNone(ev("Senior Product Designer", loc), loc)

    def test_other_cities_rejected(self):
        for loc in ["Mumbai, India", "Hyderabad", "Gurugram, Haryana, India", "San Francisco, CA",
                    "London", "Singapore"]:
            self.assertIsNone(ev("Senior Product Designer", loc), loc)

    def test_india_without_city_kept(self):
        self.assertEqual(ev("Senior Product Designer", "India")["region"], "india")

    def test_multi_location_with_bangalore(self):
        j = ev("Senior Product Designer", "San Francisco | Bengaluru | London")
        self.assertEqual(j["region"], "bangalore")


if __name__ == "__main__":
    unittest.main()

import unittest
from scripts.probe_product_sources import classify


class SourceProbeTests(unittest.TestCase):
    def test_http_200_html_is_not_product_access(self):
        self.assertEqual(classify(200, '<html>Login</html>'), 'non_json_response')

    def test_http_200_api_error_is_not_product_access(self):
        self.assertEqual(classify(200, '{"code":"ERROR"}'), 'application_error')

    def test_auth_and_network_failures_are_distinct(self):
        self.assertEqual(classify(401, '{}'), 'access_denied')
        self.assertEqual(classify(403, '<html>Forbidden</html>'), 'access_denied')
        self.assertEqual(classify(0, '', 6), 'transport_error')

    def test_connection_response_requires_separate_product_validation(self):
        self.assertEqual(classify(200, '{"result":{"serverInfo":{}}}'), 'response_requires_review')


if __name__ == '__main__':
    unittest.main()

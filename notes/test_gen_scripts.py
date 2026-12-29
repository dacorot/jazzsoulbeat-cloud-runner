import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import gen_scripts as g
from evergreen import readings


class Gemini(unittest.TestCase):
    def setUp(self):
        p = patch.dict(os.environ, {'GEMINI_API_KEY':'test-only', 'GEMINI_MODEL':'gemini-test',
                                   'GEMINI_FREE_ONLY_CONFIRMED':'1'}, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.row = next(readings())

    @patch('gen_scripts.build_opener')
    def test_header_only(self, opener):
        opener.return_value.open.return_value = io.BytesIO(json.dumps({
            'name':'models/gemini-test','supportedGenerationMethods':['generateContent']}).encode())
        g.check()
        req = opener.return_value.open.call_args.args[0]
        self.assertEqual(req.get_method(), 'GET')
        self.assertNotIn('test-only', req.full_url)
        self.assertEqual(req.get_header('X-goog-api-key'), 'test-only')

    @patch('gen_scripts.build_opener')
    def test_missing_key(self, opener):
        del os.environ['GEMINI_API_KEY']
        with self.assertRaises(g.Hold): g.check()
        opener.assert_not_called()

    @patch('gen_scripts.build_opener')
    def test_rate_limit(self, opener):
        opener.return_value.open.side_effect = HTTPError('url',429,'test-only',{},None)
        with self.assertRaisesRegex(g.Hold, '^HTTP 429$'): g.check()
        self.assertEqual(opener.return_value.open.call_count,1)

    @patch('gen_scripts.request')
    def test_guard(self, request):
        del os.environ['GEMINI_FREE_ONLY_CONFIRMED']
        with self.assertRaises(g.Hold): g.generate_script(self.row)
        os.environ['GEMINI_FREE_ONLY_CONFIRMED']='1'
        os.environ['GEMINI_MODEL']='gemini-test/other'
        with self.assertRaises(g.Hold): g.generate_script(self.row)
        with self.assertRaises(ValueError): g.generate_script([*self.row[:2],'altered'])
        request.assert_not_called()

    @patch('gen_scripts.request')
    def test_draft(self, request):
        request.return_value={'candidates':[{'finishReason':'STOP','content':{
            'parts':[{'text':'word '*72+'end.'}]}}]}
        result=g.generate_script(self.row)
        self.assertEqual(request.call_args.args[0],'models/gemini-test:generateContent')
        self.assertEqual((result['editorial'], result['policy']),('HOLD','PRIVATE_ONLY'))

    @patch('gen_scripts.request')
    def test_incomplete(self, request):
        for candidate in ([],[{'finishReason':'SAFETY'}],[{'finishReason':'MAX_TOKENS'}]):
            request.return_value={'candidates':candidate}
            with self.assertRaises(g.Hold):g.generate_script(self.row)

    @patch('gen_scripts.request')
    def test_model_discovery(self, request):
        del os.environ['GEMINI_MODEL']
        request.return_value={'models':[dict(name='models/gemini-2.5-flash-lite',
                                              supportedGenerationMethods=['generateContent'])]}
        self.assertEqual(g.select_model(),'gemini-2.5-flash-lite')
        request.return_value={'models':[]}
        with self.assertRaises(g.Hold): g.select_model()

    @patch('gen_scripts.request')
    def test_grounded_prompt(self, request):
        request.return_value={'candidates':[{'finishReason':'SAFETY'}]}
        for row in readings():
            with self.assertRaises(g.Hold):
                g.generate_script(row)
            body=request.call_args.args[1]
            prompt=body['contents'][0]['parts'][0]['text']
            self.assertTrue(prompt.endswith(row[1]+'\n'+row[2]))
            self.assertIn('Aim for %d words'%min(102,max(74,len(row[2].split()))),prompt)
            self.assertEqual(body['generationConfig']['candidateCount'],1)

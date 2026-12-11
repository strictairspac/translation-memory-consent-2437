from unittest import TestCase
from app.domain.contracts import POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply

CTX={'actor':'demo-viewer','role':'viewer','generation':1,'revision':1}
QUERY={'text':'rough cut','client':'studio-A'}
CHANGE={'id':'TM-11','revision':3,'client':'studio-A','review_ticket':'rights-17'}

class CitationTests(TestCase):
    def result(self,query=QUERY,rows=RECORDS,context=CTX):
        return evaluate(query,rows,POLICY,context)

    def test_live_change_recomputes_result(self):
        self.assertEqual(self.result()['items'][0]['id'],'TM-11')
        update=apply('revoke_client',CHANGE,RECORDS,POLICY,CTX)['changes'][0]
        self.assertEqual(self.result(rows=[update,*RECORDS[1:]])['items'][0]['id'],'TM-22')

    def test_client_scope_never_leaks_excerpt(self):
        out=self.result(dict(QUERY,client='studio-B'))
        self.assertNotIn(RECORDS[0]['excerpt'],str(out))
        self.assertEqual(out['items'][0]['id'],'TM-22')

    def test_forged_client_does_not_override_actor(self):
        self.assertEqual(self.result(context=dict(CTX,actor='another-reader'))['items'][0]['id'],'TM-22')

    def test_alias_uses_current_dictionary(self):
        self.assertEqual(self.result(dict(QUERY,text='ROUGHCUT'))['items'][0]['id'],'TM-11')

    def test_followup_checks_permission_and_revision(self):
        anchor={'id':'TM-11','revision':3}
        query=dict(QUERY,text='why?',followup=anchor)
        self.assertEqual(self.result(query)['status'],'followup')
        self.assertEqual(self.result(dict(query,client='studio-B'))['status'],'citation-invalid')
        self.assertEqual(self.result(dict(query,followup=dict(anchor,revision=2)))['status'],'citation-invalid')

    def test_revised_decision_invalidates_old_link(self):
        updated=apply('replace_decision',{'id':'TM-11','revision':3,'review_ticket':'edit-9','note':'已审核新译法。','excerpt':'new decision','timecode':'00:04:18'},RECORDS,POLICY,CTX)['changes'][0]
        old=dict(QUERY,followup={'id':'TM-11','revision':3})
        self.assertEqual(self.result(old,[updated,*RECORDS[1:]])['status'],'citation-invalid')
        new=dict(QUERY,followup={'id':'TM-11','revision':4})
        self.assertEqual(self.result(new,[updated,*RECORDS[1:]])['response'],'已审核新译法。')

    def test_bad_record_degrades_without_exposing_it(self):
        bad=dict(RECORDS[0],timecode=None)
        self.assertEqual(self.result(rows=[bad,*RECORDS[1:]])['items'][0]['id'],'TM-22')

    def test_stale_or_public_revocation_rejected(self):
        for payload in (dict(CHANGE,revision=2),dict(CHANGE,id='TM-22',revision=1)):
            with self.assertRaises(ValueError):
                apply('revoke_client',payload,RECORDS,POLICY,CTX)

    def test_dirty_anchor_and_no_approved_term(self):
        with self.assertRaises(ValueError):
            self.result(dict(QUERY,followup={'id':'TM-11','revision':True}))
        self.assertEqual(self.result(dict(QUERY,text='unknown-term'))['items'],[])

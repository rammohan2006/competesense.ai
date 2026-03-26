import asyncio, json
from backend.analysis.pipeline import AnalysisPipeline
from backend.analysis.models import AnalysisRequest, CompetitorInput

async def test():
    p = AnalysisPipeline()
    req = AnalysisRequest(
        my_company='TestCorp',
        competitors=[CompetitorInput(name='Stripe', url='https://stripe.com')]
    )
    report = await p.run(req)
    data = report.model_dump(mode='json')
    print('INSIGHTS:', len(data['insights']))
    for ins in data['insights']:
        t = ins['type']
        txt = ins['insight'][:120]
        print(f'  [{t}] {txt}...')
    print('RECOMMENDATIONS:', len(data['recommendations']))
    for rec in data['recommendations']:
        p_val = rec['priority']
        txt = rec['recommendation'][:120]
        print(f'  [P:{p_val}] {txt}...')
    await p.close()

asyncio.run(test())

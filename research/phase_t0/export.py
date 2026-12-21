"""Curated aggregate evidence only: never export prompts, outputs, vectors or weights."""
import argparse
import json
from pathlib import Path
from .audit import load,dump,file_digest
from .data import validate_input_split

def read(p):return json.loads(p.read_text())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('storage',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args();s=a.storage;runs=s/'runs';d=s/'data/pilot-v4'
    isolation=validate_input_split(d);manifest=read(d/'manifest.json')
    models=[dict(id=x['id'],revision=x['revision'],license=x['license'],
                 precision='bf16'if x['precision']=='fp16'else x['precision'],
                 files=x['files'],tokenizer_sha256=x['tokenizer_sha256'])for x in read(s/'model-registry.json')]
    q3=read(s/'model3-q4-identity.json')
    models.append(dict(id=q3['id'],revision=q3['revision'],license='Qwen Research, noncommercial',
                       precision='q4',quantization=q3['quantization'],files=q3['weights'],
                       tokenizer_sha256=q3['tokenizer_sha256']))
    matrix=[]
    for folder in sorted(runs.glob('probe*')):
        if not(folder/'model/result.json').exists():continue
        config=read(folder/'model/run_config.json');result=read(folder/'model/result.json');guard=read(folder/'guard.json')
        assert result['updated_tensors']>0 and result['initial_sha256']!=result['trained_sha256']
        steps=list(load(folder/'model/steps.jsonl'))
        matrix.append(dict(name=folder.name,parameters=config['total_parameters'],
          trainable_parameters=config['trainable_parameters'],weight_bytes=config['weight_bytes'],
          sequence=config['probe_length'],target=config.get('probe_target_length',128),
          layers=config['layers'],rank=config['rank'],checkpoint=config['checkpoint'],steps=result['steps'],
          tokens_per_second=result['mean_tokens_per_second'],step_seconds=result['mean_step_seconds'],
          peak_mlx_bytes=result['peak_mlx_bytes'],peak_rss=guard['peak_rss'],
          swap_growth=guard['peak_swap_growth'],wall_seconds=guard['seconds'],
          status='three-step compute probe'if result['steps']==3 else result['stop'],
          initial_sha256=result['initial_sha256'],adapter_sha256=result['trained_sha256']))
    training=[];evaluations=[]
    for name in ['formal15-raw','formal15-consistent','formal15-seed22']:
        folder=runs/name;config=read(folder/'model/run_config.json');result=read(folder/'model/result.json')
        guard=read(folder/'guard.json')
        assert guard['exit_code']==0 and result['stop']=='complete'and result['steps']==len(list(load(d/'train.jsonl')))
        training.append(dict(name=name,seed=config['seed'],steps=result['steps'],batch_size=1,
          accumulation=config['accumulate'],layers=config['layers'],rank=config['rank'],lr=config['lr'],
          total_parameters=config['total_parameters'],trainable_parameters=config['trainable_parameters'],
          data_sha256=config['data_sha256'],training_code_sha256=config.get('training_code_sha256'),
          input_tokens_one_pass=config['prompt_tokens'],answer_tokens_one_pass=config['target_tokens'],
          initial_validation_loss=result['initial_validation_loss'],final_validation_loss=result['final_validation_loss'],
          updated_tensors=result['updated_tensors'],peak_mlx_bytes=result['peak_mlx_bytes'],
          tokens_per_second=result['mean_tokens_per_second'],step_seconds=result['mean_step_seconds'],
          update_seconds=result['seconds'],guard_seconds=guard['seconds'],swap_growth=guard['peak_swap_growth'],
          initial_sha256=result['initial_sha256'],adapter_sha256=result['trained_sha256']))
    for name in ['formal15-base','formal15-raw-eval','formal15-consistent-eval','formal15-seed22-eval','formal15-online-eval']:
        folder=runs/name/'evaluation'
        if not(folder/'summary.json').exists():
            assert name=='formal15-online-eval','Missing required formal evaluation'
            continue
        summary=read(folder/'summary.json')
        assert summary['evaluation_sha256']==manifest['files']['evaluation']
        assert summary['groups']['primary']['n']==24
        reload=read(folder/'reload-verification.json')if(folder/'reload-verification.json').exists()else None
        if name!='formal15-base':assert reload and reload['difference']<1e-4
        evaluations.append(dict(name=name,groups=summary['groups'],conditions=summary['conditions'],
          output_ledger_sha256=summary['results_sha256'],reload=reload))
    online=None
    if(runs/'formal15-online/model/result.json').exists():
        x=read(runs/'formal15-online/model/result.json')
        online={k:x[k]for k in ['method','groups','group_size','temperature','seed','lr','rollouts','binary',
          'null_excluded','updates','updated_tensors','before_sha256','after_sha256','seconds',
          'peak_mlx_bytes','limitations']}
    elif(runs/'formal15-online/guard.json').exists():
        guard=read(runs/'formal15-online/guard.json')
        online=dict(status='failed_before_result',exit_code=guard['exit_code'],guard_stop=guard['guard_stop'])
    report=dict(schema='phase-t0-local-training-1',baseline='88ca4e34fd2843077c9e91717e08f7e90539b898',
      paid_model_requests=0,published_weights=False,hardware=dict(mac='Apple M4, 16GiB',windows='GTX1650,4GiB'),
      dataset=dict(counts=manifest['counts'],isolation=isolation,sha256=manifest['files'],
                   unique_training_functions=8,token_statistics=read(d/'token-stats.json')),
      models=models,matrix=matrix,training=training,evaluations=evaluations,online=online,
      inference_probes=read(s/'inference-matrix.json'),
      delivered_trajectory_statistics=read(s/'data/complete-traces/summary.json'),
      data_strategy_pairwise=read(s/'formal-data-paired.json')['comparisons']['formal15-consistent-eval'],
      paired_to_base=read(s/'formal-paired.json')['comparisons'],
      online_paired_to_warm_start=read(s/'formal-online-paired.json')['comparisons']['formal15-online-eval'],
      online_mechanism=read(s/'online-mechanism-audit-v2.json'),
      local_error_diagnostics=dict(method=read(s/'local-error-diagnostics.json')['method'],
        models={k:v['strata']for k,v in read(s/'local-error-diagnostics.json')['models'].items()}),
      development_correction=dict(old_primary='6/24, invalid as independent estimate because8 exact inputs overlapped',
        old_unseen_combo='3/8',old_independent_source='0/8',action='all formal models retrained from base on input-group split',
        stopped_old_control='partial, excluded from matched-budget comparisons'),
      resource_incident='Own whole-weight hashing caused swap growth; guard stopped old training at29. Streaming hash and exact Adam/adapter/sample-order recovery were verified; raw evidence retained.',
      limitations=['No broad engineering-source generalization from two sources.',
        'Three-step probes do not prove sustained full-layer training.',
        '4B/7B LLM training not measured; no impossibility claim.',
        'Raw model/data/score vectors remain private.'])
    dump(a.out,report);print('Exported aggregate evidence',a.out)

if __name__=='__main__':main()

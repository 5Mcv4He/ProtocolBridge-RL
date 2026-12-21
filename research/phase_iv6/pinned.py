"""Only complete receipt indexes. Never add the pilot or another cumulative prefix."""
from .coverage import ROOT


def release(args):
    args.index = ROOT/'calibration/through-2698.jsonl'
    args.sha256 = '136e838476dd1bdddf6661b7030e7db5af98107e318994c9bea4a3b0eee6a776'
    args.wide = (ROOT/'windows',ROOT/'windows/complete.jsonl',
                 'f1f038721286e5ce8c70c22b2ad3a692c75340038525f2c46fdfa644a68b48a2')
    args.allowance = (ROOT/'allowance',ROOT/'allowance/index.jsonl',
                      '6f46d1b631ebd4331204fea2c0a9f58eee6a248ad88991a4d2c4c21afd8a17d9')
    args.field = []
    for name,jobs,index,logs in [
        ('finite','field-jobs.jsonl','d1b7afdc68935a3b293c258005eb2586fe451b9c6e56833547065d9c50b3c829',
         'bf8cf735e62fb56d1465679a977087aee8b141dd627951fb88c3dd655675e6c5'),
        ('activities','active-jobs.jsonl','79a3b03aff8aa7590b08f02b222f097469b36370101581d1013e47fc99da9be0',
         '4caea750e016288cffb8f3d5dc057d5da0ee93e3aa95fa9d2a0fe748fd8c785a'),
        ('material','material-jobs.jsonl','6bd8aa2f4b2877b03580b2a92f32947b84b7a1b750a71ee29c156617879c0790',
         'cadca6483fed55512db10b826604d1a01735c105966a3ab3b6be46125cfd3d6a'),
        ('retirement','site-jobs.jsonl','1cc04528eda70efdf30a6b01afd338754057b7ed58ab8cf276766a66014e72a8',
         '0ae80419a84ef8cf545e085c264279884a733df863f9dcb71b58055361178882')]:
        root = ROOT/name
        args.field.append((root,root/'index.jsonl',index,root/jobs,logs))
    args.serial = True
    args.continuation = (ROOT/'continuation','cdca2d3fa304f38657000b17e7c2e62d32645ace5fe0cfac6bba255e023f312b')
    args.earlier = (ROOT/'earlier','5625867d1d4dc34fb7064736853ed083872e37b3d8ae52779869664949666b34')

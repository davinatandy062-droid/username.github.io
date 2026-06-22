"""
批量导入真实语文题目
Usage: python -m app.data.import_questions
"""
import asyncio
from sqlalchemy import select
from app.database import async_session_factory
from app.models import (
    DifficultyLevel, Grade, KnowledgeCategory, KnowledgePoint,
    Question, QuestionType, Unit,
)

GRADE_DIFF = {1:"低年级",2:"低年级",3:"中年级",4:"中年级",5:"高年级",6:"高年级"}
TYPE_MAP = {"选择题":"选择题","填空题":"填空题","判断题":"阅读客观题"}

# ====== 题目数据 ======
DATA = [
 {"id":1,"grade":1,"type":"选择题","question":"下列哪个拼音是苹果的正确读音？","options":["píng guǒ","pín guǒ","píng gǒu","pín gǒu"],"answer":"píng guǒ","knowledge":"拼音-水果"},
 {"id":2,"grade":1,"type":"选择题","question":"b和ǎ拼在一起是什么？","options":["bǎ","bà","pǎ","bā"],"answer":"bǎ","knowledge":"拼音-声母韵母拼读"},
 {"id":3,"grade":1,"type":"选择题","question":"下面哪个字的声调是二声？","options":["妈","麻","马","骂"],"answer":"麻","knowledge":"拼音-声调"},
 {"id":4,"grade":1,"type":"填空题","question":"天的拼音是___。","options":[],"answer":"tiān","knowledge":"拼音-整体认读"},
 {"id":5,"grade":1,"type":"判断题","question":"鱼的拼音是yǘ。","options":[],"answer":"错误","knowledge":"拼音-ü拼写规则"},
 {"id":6,"grade":1,"type":"选择题","question":"水字有几画？","options":["3画","4画","5画","6画"],"answer":"4画","knowledge":"汉字-笔画"},
 {"id":7,"grade":1,"type":"填空题","question":"火的笔顺是___。","options":[],"answer":"点、撇、撇、捺","knowledge":"汉字-笔顺"},
 {"id":8,"grade":1,"type":"选择题","question":"与大意思相反的字是？","options":["多","少","小","高"],"answer":"小","knowledge":"字词-反义词"},
 {"id":9,"grade":1,"type":"判断题","question":"日和目的笔画数相同。","options":[],"answer":"错误","knowledge":"汉字-字形比较"},
 {"id":10,"grade":1,"type":"选择题","question":"一头牛中头是什么词？","options":["名词","动词","量词","形容词"],"answer":"量词","knowledge":"词性-量词"},
 {"id":11,"grade":1,"type":"选择题","question":"选出不同类的一项。","options":["春天","夏天","秋天","天气"],"answer":"天气","knowledge":"词语-分类"},
 {"id":12,"grade":1,"type":"填空题","question":"弯弯的___，小小的___。补全课文内容。","options":[],"answer":"月儿 船","knowledge":"课文-背诵"},
 {"id":13,"grade":1,"type":"选择题","question":"我是中国人。这句话有几个字？","options":["4个","5个","6个","7个"],"answer":"5个","knowledge":"句子-数句子字数"},
 {"id":14,"grade":1,"type":"选择题","question":"下列哪个字是整体认读音节？","options":["他","日","可","你"],"answer":"日","knowledge":"拼音-整体认读音节"},
 {"id":15,"grade":1,"type":"判断题","question":"zhi不是整体认读音节。","options":[],"answer":"错误","knowledge":"拼音-整体认读音节"},
 {"id":16,"grade":1,"type":"选择题","question":"云的部首是什么？","options":["一","二","土","厶"],"answer":"二","knowledge":"汉字-部首"},
 {"id":17,"grade":1,"type":"填空题","question":"虫字加一笔可以变成___。","options":[],"answer":"虽或蛇","knowledge":"汉字-加一笔"},
 {"id":18,"grade":1,"type":"选择题","question":"老师的老字读音是？","options":["láo","lǎo","lào","lāo"],"answer":"lǎo","knowledge":"拼音-声调"},
 {"id":19,"grade":1,"type":"选择题","question":"《咏鹅》的作者是？","options":["李白","骆宾王","杜甫","白居易"],"answer":"骆宾王","knowledge":"古诗-作者"},
 {"id":20,"grade":1,"type":"填空题","question":"白毛浮绿水，___。","options":[],"answer":"红掌拨清波","knowledge":"古诗-默写"},
 {"id":21,"grade":1,"type":"判断题","question":"山的第二笔是竖折。","options":[],"answer":"错误","knowledge":"汉字-笔顺"},
 {"id":22,"grade":1,"type":"选择题","question":"早上好的英文是Good morning，那早上的反义词是？","options":["中午","下午","晚上","白天"],"answer":"晚上","knowledge":"词语-反义词"},
 {"id":23,"grade":1,"type":"选择题","question":"爸爸和妈妈都是？","options":["动词","名词","形容词","数词"],"answer":"名词","knowledge":"词性-名词"},
 {"id":24,"grade":1,"type":"填空题","question":"一片两片三四片下一句是___。","options":[],"answer":"五片六片七八片","knowledge":"课文-数字诗"},
 {"id":25,"grade":1,"type":"选择题","question":"哪个词语可以形容天空？","options":["蓝蓝的","绿绿的","红红的","黄黄的"],"answer":"蓝蓝的","knowledge":"词语-搭配"},
 {"id":26,"grade":1,"type":"选择题","question":"目字多一横是？","options":["日","自","白","田"],"answer":"自","knowledge":"汉字-字形变化"},
 {"id":27,"grade":1,"type":"判断题","question":"u和ü都是单韵母。","options":[],"answer":"正确","knowledge":"拼音-韵母"},
 {"id":28,"grade":1,"type":"填空题","question":"花的拼音是___。","options":[],"answer":"huā","knowledge":"拼音-三拼音节"},
 {"id":29,"grade":1,"type":"选择题","question":"《小小的船》中船指的是什么？","options":["月亮","小船","星星","云朵"],"answer":"月亮","knowledge":"课文理解"},
 {"id":30,"grade":1,"type":"选择题","question":"下列哪个字是翘舌音？","options":["三","四","十","一"],"answer":"十","knowledge":"拼音-平翘舌"},
 {"id":31,"grade":1,"type":"判断题","question":"雨的第三笔是横折钩。","options":[],"answer":"正确","knowledge":"汉字-笔顺"},
 {"id":32,"grade":1,"type":"填空题","question":"远看山有色下一句___。","options":[],"answer":"近听水无声","knowledge":"古诗-画"},
 {"id":33,"grade":1,"type":"选择题","question":"我们的们读几声？","options":["一声","二声","三声","轻声"],"answer":"轻声","knowledge":"拼音-轻声"},
 {"id":34,"grade":1,"type":"选择题","question":"下面不是文具的是？","options":["铅笔","尺子","书本","苹果"],"answer":"苹果","knowledge":"词语-分类"},
 {"id":35,"grade":1,"type":"填空题","question":"大字加一笔可以变成___。","options":[],"answer":"天/太/犬","knowledge":"汉字-加笔"},
 {"id":36,"grade":1,"type":"判断题","question":"j q x和ü相拼时两点要去掉。","options":[],"answer":"正确","knowledge":"拼音-拼写规则"},
 {"id":37,"grade":1,"type":"选择题","question":"红掌拨清波中拨的意思是？","options":["拔","划动","打","扔"],"answer":"划动","knowledge":"古诗-字词理解"},
 {"id":38,"grade":1,"type":"选择题","question":"下列哪个不是表示颜色的词？","options":["红","蓝","快","绿"],"answer":"快","knowledge":"词语-分类"},
 {"id":39,"grade":1,"type":"填空题","question":"一二三四五，___。","options":[],"answer":"金木水火土","knowledge":"课文-背诵"},
 {"id":40,"grade":1,"type":"判断题","question":"耳的第三笔是竖。","options":[],"answer":"正确","knowledge":"汉字-笔顺"},
 {"id":41,"grade":1,"type":"选择题","question":"桥字的偏旁是？","options":["木","乔","大","天"],"answer":"木","knowledge":"汉字-偏旁"},
 {"id":42,"grade":1,"type":"选择题","question":"西瓜的瓜拼音是？","options":["guā","gā","guá","guà"],"answer":"guā","knowledge":"拼音-三拼"},
 {"id":43,"grade":1,"type":"填空题","question":"荷叶圆圆中圆圆的是形容___。","options":[],"answer":"荷叶的形状","knowledge":"课文-词语理解"},
 {"id":44,"grade":1,"type":"判断题","question":"我的第五笔是点。","options":[],"answer":"正确","knowledge":"汉字-笔顺"},
 {"id":45,"grade":1,"type":"选择题","question":"和来意思相反的词是？","options":["去","回","走","跑"],"answer":"去","knowledge":"反义词"},
 {"id":46,"grade":1,"type":"选择题","question":"春天来了中了读？","options":["le","liǎo","lē","lè"],"answer":"le","knowledge":"拼音-轻声"},
 {"id":47,"grade":1,"type":"填空题","question":"鹅鹅鹅下一句___。","options":[],"answer":"曲项向天歌","knowledge":"古诗-默写"},
 {"id":48,"grade":1,"type":"判断题","question":"口和中的笔画数一样。","options":[],"answer":"错误","knowledge":"汉字-笔画"},
 {"id":49,"grade":1,"type":"选择题","question":"书包的书声母是？","options":["s","sh","x","zh"],"answer":"sh","knowledge":"拼音-声母"},
 {"id":50,"grade":1,"type":"填空题","question":"太阳的太拼音是___。","options":[],"answer":"tài","knowledge":"拼音-复韵母"},
 {"id":51,"grade":2,"type":"选择题","question":"勤劳的反义词是？","options":["懒惰","辛苦","努力","勤快"],"answer":"懒惰","knowledge":"词语-反义词"},
 {"id":52,"grade":2,"type":"选择题","question":"风筝的筝读什么声调？","options":["一声","二声","三声","轻声"],"answer":"轻声","knowledge":"拼音-轻声"},
 {"id":53,"grade":2,"type":"填空题","question":"___，二月春风似剪刀。","options":[],"answer":"不知细叶谁裁出","knowledge":"古诗-默写"},
 {"id":54,"grade":2,"type":"判断题","question":"坐井观天是一个寓言故事。","options":[],"answer":"正确","knowledge":"成语-寓言"},
 {"id":55,"grade":2,"type":"选择题","question":"下列哪组词都表示动作？","options":["跑 跳 唱 吃","花 草 树 木","红 大 高 远","我 你 他 她"],"answer":"跑 跳 唱 吃","knowledge":"词性-动词"},
 {"id":56,"grade":2,"type":"选择题","question":"温暖的阳光中温暖可以换成？","options":["暖和","寒冷","炎热","凉爽"],"answer":"暖和","knowledge":"词语-近义词"},
 {"id":57,"grade":2,"type":"填空题","question":"___，万条垂下绿丝绦。","options":[],"answer":"碧玉妆成一树高","knowledge":"古诗-咏柳"},
 {"id":58,"grade":2,"type":"判断题","question":"狐假虎威中的假是假装的意思。","options":[],"answer":"错误","knowledge":"成语-理解"},
 {"id":59,"grade":2,"type":"选择题","question":"雨过天晴后面可以接？","options":["风和日丽","倾盆大雨","狂风暴雨","电闪雷鸣"],"answer":"风和日丽","knowledge":"词语-搭配"},
 {"id":60,"grade":2,"type":"选择题","question":"下面哪个字是后鼻音？","options":["金","近","京","今"],"answer":"京","knowledge":"拼音-前后鼻音"},
 {"id":61,"grade":2,"type":"填空题","question":"___，门泊东吴万里船。","options":[],"answer":"窗含西岭千秋雪","knowledge":"古诗-绝句"},
 {"id":62,"grade":2,"type":"判断题","question":"《小蝌蚪找妈妈》是一篇童话。","options":[],"answer":"正确","knowledge":"课文-体裁"},
 {"id":63,"grade":2,"type":"选择题","question":"急得直哭中直的意思？","options":["笔直","一直","一个劲儿地","正确"],"answer":"一个劲儿地","knowledge":"字词-多义字"},
 {"id":64,"grade":2,"type":"选择题","question":"浇花的浇部首是？","options":["氵","火","木","土"],"answer":"氵","knowledge":"汉字-部首"},
 {"id":65,"grade":2,"type":"填空题","question":"___，手可摘星辰。","options":[],"answer":"危楼高百尺","knowledge":"古诗-夜宿山寺"},
 {"id":66,"grade":2,"type":"判断题","question":"狼吞虎咽形容吃东西又猛又急。","options":[],"answer":"正确","knowledge":"成语-理解"},
 {"id":67,"grade":2,"type":"选择题","question":"下列哪个句子标点正确？","options":["今天真热啊！","今天真热啊？","今天真热啊。","今天真热啊,"],"answer":"今天真热啊！","knowledge":"标点-感叹号"},
 {"id":68,"grade":2,"type":"选择题","question":"小明把花瓶打碎了。改为被字句。","options":["花瓶被小明打碎了。","小明被打碎了花瓶。","花瓶打碎了小明。","打碎花瓶被小明。"],"answer":"花瓶被小明打碎了。","knowledge":"句式-被字句"},
 {"id":69,"grade":2,"type":"填空题","question":"___，黄河入海流。","options":[],"answer":"白日依山尽","knowledge":"古诗-登鹳雀楼"},
 {"id":70,"grade":2,"type":"判断题","question":"种子和种地的种读音相同。","options":[],"answer":"错误","knowledge":"多音字"},
 {"id":71,"grade":2,"type":"选择题","question":"鲜艳的红领巾中鲜艳的近义词？","options":["艳丽","暗淡","朴素","新鲜"],"answer":"艳丽","knowledge":"近义词"},
 {"id":72,"grade":2,"type":"选择题","question":"《村居》描写的是哪个季节？","options":["春","夏","秋","冬"],"answer":"春","knowledge":"古诗-内容理解"},
 {"id":73,"grade":2,"type":"填空题","question":"___，春风吹又生。","options":[],"answer":"野火烧不尽","knowledge":"古诗-草"},
 {"id":74,"grade":2,"type":"判断题","question":"冰天雪地是描写夏天的词语。","options":[],"answer":"错误","knowledge":"词语-季节"},
 {"id":75,"grade":2,"type":"选择题","question":"他跑得很快。中得的读音是？","options":["de","dé","děi","dē"],"answer":"de","knowledge":"拼音-轻声"},
 {"id":76,"grade":2,"type":"选择题","question":"下列哪个词语搭配错误？","options":["明亮的教室","灿烂的阳光","茂密的空气","清澈的河水"],"answer":"茂密的空气","knowledge":"词语-搭配"},
 {"id":77,"grade":2,"type":"填空题","question":"___，疑是银河落九天。","options":[],"answer":"飞流直下三千尺","knowledge":"古诗-望庐山瀑布"},
 {"id":78,"grade":2,"type":"判断题","question":"儿童相见不相识下一句是笑问客从何处来。","options":[],"answer":"正确","knowledge":"古诗-回乡偶书"},
 {"id":79,"grade":2,"type":"选择题","question":"《曹冲称象》中曹冲用了什么方法？","options":["用大秤","把大象赶上船","用石头替换大象","直接称"],"answer":"用石头替换大象","knowledge":"课文-理解"},
 {"id":80,"grade":2,"type":"选择题","question":"无边无际中际的意思是？","options":["边","中间","里面","天空"],"answer":"边","knowledge":"字词-释义"},
 {"id":81,"grade":2,"type":"填空题","question":"___，凌寒独自开。","options":[],"answer":"墙角数枝梅","knowledge":"古诗-梅花"},
 {"id":82,"grade":2,"type":"判断题","question":"秀丽神奇可以用来形容景色。","options":[],"answer":"正确","knowledge":"词语-运用"},
 {"id":83,"grade":2,"type":"选择题","question":"小猫钓鱼的故事告诉我们？","options":["要一心一意","要多钓鱼","要爱护动物","不要钓鱼"],"answer":"要一心一意","knowledge":"课文-寓意"},
 {"id":84,"grade":2,"type":"选择题","question":"纸张的纸部首是？","options":["纟","氏","巾","丶"],"answer":"纟","knowledge":"汉字-部首"},
 {"id":85,"grade":2,"type":"填空题","question":"___，万径人踪灭。","options":[],"answer":"千山鸟飞绝","knowledge":"古诗-江雪"},
 {"id":86,"grade":2,"type":"判断题","question":"琴字的最后一笔是横。","options":[],"answer":"错误","knowledge":"汉字-笔顺"},
 {"id":87,"grade":2,"type":"选择题","question":"高兴极了和难过极了是？","options":["近义词","反义词","都是形容词短语","没有关系"],"answer":"都是形容词短语","knowledge":"短语-结构"},
 {"id":88,"grade":2,"type":"选择题","question":"哪一项的好读三声？","options":["好事","爱好","好看","好人"],"answer":"爱好","knowledge":"多音字"},
 {"id":89,"grade":2,"type":"填空题","question":"___，映日荷花别样红。","options":[],"answer":"接天莲叶无穷碧","knowledge":"古诗-晓出净慈寺送林子方"},
 {"id":90,"grade":2,"type":"判断题","question":"狐假虎威中狐狸借着老虎的威风吓跑了百兽。","options":[],"answer":"正确","knowledge":"成语-故事"},
 {"id":91,"grade":2,"type":"选择题","question":"下列哪个句子是比喻句？","options":["他像他爸爸。","月亮像小船。","我今天好像见过他。","他好像生病了。"],"answer":"月亮像小船。","knowledge":"修辞-比喻"},
 {"id":92,"grade":2,"type":"选择题","question":"北京是中国的首都。中首都指？","options":["主要城市","大城市","国家最高政权机关所在地","美丽城市"],"answer":"国家最高政权机关所在地","knowledge":"词语-概念"},
 {"id":93,"grade":2,"type":"填空题","question":"___，春来江水绿如蓝。","options":[],"answer":"日出江花红胜火","knowledge":"古诗-忆江南"},
 {"id":94,"grade":2,"type":"判断题","question":"四海为家意思是到处都可以当作自己的家。","options":[],"answer":"正确","knowledge":"成语-理解"},
 {"id":95,"grade":2,"type":"选择题","question":"专心致志的近义词是？","options":["三心二意","一心一意","心不在焉","马虎"],"answer":"一心一意","knowledge":"成语-近义"},
 {"id":96,"grade":2,"type":"选择题","question":"他的画一挂出来，就有许多人观赏。用一……就……造句。","options":["我一回家就开始写作业。","他一回家写作业。","一回家我就写作业他。","我一就回家写作业。"],"answer":"我一回家就开始写作业。","knowledge":"句式-关联词"},
 {"id":97,"grade":2,"type":"填空题","question":"___，万紫千红总是春。","options":[],"answer":"等闲识得东风面","knowledge":"古诗-春日"},
 {"id":98,"grade":2,"type":"判断题","question":"秋天的雨是一篇描写秋天的课文。","options":[],"answer":"正确","knowledge":"课文-内容"},
 {"id":99,"grade":2,"type":"选择题","question":"车字第三笔是什么？","options":["横","竖","撇","折"],"answer":"横","knowledge":"汉字-笔顺"},
 {"id":100,"grade":2,"type":"填空题","question":"___，霜叶红于二月花。","options":[],"answer":"停车坐爱枫林晚","knowledge":"古诗-山行"},
]

ALL_CATS = [
    "拼音","汉字","字词","古诗","阅读","习作","口语交际","综合",
    "词语","成语","课文","句子","修辞","关联词","标点","病句",
    "多音字","近义词","反义词","文学常识","文化常识","名著",
    "文言文","名言","句式","描写方法","语言形式","词性",
    "短语","量词","寓言","体裁","字形","笔画","笔顺","部首",
]


async def main():
    async with async_session_factory() as s:
        grades = {g.sort_order: g for g in (await s.execute(select(Grade))).scalars().all()}
        qtypes = {qt.name: qt for qt in (await s.execute(select(QuestionType))).scalars().all()}
        diffs = {d.name: d for d in (await s.execute(select(DifficultyLevel))).scalars().all()}
        cats = {c.name: c for c in (await s.execute(select(KnowledgeCategory))).scalars().all()}
        for cn in ALL_CATS:
            if cn not in cats:
                kc = KnowledgeCategory(name=cn, sort_order=len(cats)+1)
                s.add(kc)
                cats[cn] = kc
        await s.flush()

        kps = {(kp.content, kp.category.name): kp
               for kp in (await s.execute(select(KnowledgePoint))).scalars().all()}
        units = list((await s.execute(select(Unit))).scalars().all())
        default_unit = units[0]

        count = 0
        for item in DATA:
            try:
                grade_num = item["grade"]
                grade = grades.get(grade_num)
                if not grade: continue
                diff = diffs.get(GRADE_DIFF[grade_num])
                qt = qtypes.get(TYPE_MAP[item["type"]])
                if not diff or not qt: continue

                know = item["knowledge"].split("-", 1)
                cat_name = know[0]
                kp_text = know[1] if len(know) > 1 else item["knowledge"]
                cat = cats.get(cat_name)
                if not cat: continue

                kp_key = (kp_text, cat_name)
                if kp_key not in kps:
                    kp = KnowledgePoint(unit_id=default_unit.id, category_id=cat.id,
                                        content=kp_text, requirement_level="识记")
                    s.add(kp)
                    await s.flush()
                    kps[kp_key] = kp
                kp = kps[kp_key]

                raw_opts = item.get("options", [])
                if isinstance(raw_opts, list) and len(raw_opts) > 0:
                    opts = [{"label": chr(65+i), "text": t} for i, t in enumerate(raw_opts)]
                else:
                    opts = {"type": "true_false"} if item["type"] == "判断题" else {"type": "fill_blank"}

                q = Question(
                    unit_id=default_unit.id, knowledge_point_id=kp.id,
                    question_type_id=qt.id, difficulty_level_id=diff.id,
                    stem=item["question"], options=opts,
                    answer=str(item["answer"]), score=2.0,
                    is_subjective=False, tags=[cat_name, item["type"], grade.name],
                )
                s.add(q)
                count += 1
                if count % 30 == 0:
                    await s.flush()
                    print(f"  ... {count} questions")
            except Exception as e:
                print(f"  SKIP id={item['id']}: {e}")

        await s.commit()
        print(f"Imported {count} questions successfully.")


if __name__ == "__main__":
    asyncio.run(main())

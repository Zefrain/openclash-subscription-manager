# OpenAI supported locations checked 2026-12-28. UA has subregional exceptions.
# https://help.openai.com/en/articles/7947663
ALLOW=%w[AD AE AF AG AL AM AO AR AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BR BS BT BW BZ CA CD CF CG CH CI CL CM CO CR CV CY CZ DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FM FO FR GA GB GD GE GF GH GL GM GN GP GQ GR GT GW GY HN HR HT HU ID IE IL IN IQ IS IT JM JO JP KE KG KH KI KM KN KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MQ MR MT MU MV MW MX MY MZ NA NC NE NG NI NL NO NP NR NZ OM PA PE PF PG PH PK PL PM PS PT PW PY QA RE RO RS RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SZ TD TF TG TH TJ TL TM TN TO TR TT TV TW TZ UG US UY UZ VA VC VN VU WF WS YE YT ZA ZM ZW]
ISO=%w[AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW]
ZH={"安道爾"=>"AD","阿拉伯聯合大公國"=>"AE","阿富汗"=>"AF","安地卡及巴布達"=>"AG","安奎拉"=>"AI","阿爾巴尼亞"=>"AL","亞美尼亞"=>"AM","安哥拉"=>"AO","南極洲"=>"AQ","阿根廷"=>"AR","美屬薩摩亞"=>"AS","奧地利"=>"AT","澳洲"=>"AU","荷屬阿魯巴"=>"AW","奧蘭群島"=>"AX","亞塞拜然"=>"AZ","波士尼亞與赫塞哥維納"=>"BA","巴貝多"=>"BB","孟加拉"=>"BD","比利時"=>"BE","布吉納法索"=>"BF","保加利亞"=>"BG","巴林"=>"BH","蒲隆地"=>"BI","貝南"=>"BJ","聖巴瑟米"=>"BL","百慕達"=>"BM","汶萊"=>"BN","玻利維亞"=>"BO","荷蘭加勒比區"=>"BQ","巴西"=>"BR","巴哈馬"=>"BS","不丹"=>"BT","布威島"=>"BV","波札那"=>"BW","白俄羅斯"=>"BY","貝里斯"=>"BZ","加拿大"=>"CA","科克斯（基靈）群島"=>"CC","剛果（金夏沙）"=>"CD","中非共和國"=>"CF","剛果（布拉薩）"=>"CG","瑞士"=>"CH","象牙海岸"=>"CI","庫克群島"=>"CK","智利"=>"CL","喀麥隆"=>"CM","中國"=>"CN","哥倫比亞"=>"CO","哥斯大黎加"=>"CR","古巴"=>"CU","維德角"=>"CV","庫拉索"=>"CW","聖誕島"=>"CX","賽普勒斯"=>"CY","捷克"=>"CZ","德國"=>"DE","吉布地"=>"DJ","丹麥"=>"DK","多米尼克"=>"DM","多明尼加共和國"=>"DO","阿爾及利亞"=>"DZ","厄瓜多"=>"EC","愛沙尼亞"=>"EE","埃及"=>"EG","西撒哈拉"=>"EH","厄利垂亞"=>"ER","西班牙"=>"ES","衣索比亞"=>"ET","芬蘭"=>"FI","斐濟"=>"FJ","福克蘭群島"=>"FK","密克羅尼西亞"=>"FM","法羅群島"=>"FO","法國"=>"FR","加彭"=>"GA","英國"=>"GB","格瑞那達"=>"GD","喬治亞"=>"GE","法屬圭亞那"=>"GF","根息"=>"GG","迦納"=>"GH","直布羅陀"=>"GI","格陵蘭"=>"GL","甘比亞"=>"GM","幾內亞"=>"GN","瓜地洛普"=>"GP","赤道幾內亞"=>"GQ","希臘"=>"GR","南喬治亞與南三明治群島"=>"GS","瓜地馬拉"=>"GT","關島"=>"GU","幾內亞比索"=>"GW","蓋亞那"=>"GY","中國香港特別行政區"=>"HK","赫德島及麥唐納群島"=>"HM","宏都拉斯"=>"HN","克羅埃西亞"=>"HR","海地"=>"HT","匈牙利"=>"HU","印尼"=>"ID","愛爾蘭"=>"IE","以色列"=>"IL","曼島"=>"IM","印度"=>"IN","英屬印度洋領地"=>"IO","伊拉克"=>"IQ","伊朗"=>"IR","冰島"=>"IS","義大利"=>"IT","澤西島"=>"JE","牙買加"=>"JM","約旦"=>"JO","日本"=>"JP","肯亞"=>"KE","吉爾吉斯"=>"KG","柬埔寨"=>"KH","吉里巴斯"=>"KI","葛摩"=>"KM","聖克里斯多福及尼維斯"=>"KN","北韓"=>"KP","南韓"=>"KR","科威特"=>"KW","開曼群島"=>"KY","哈薩克"=>"KZ","寮國"=>"LA","黎巴嫩"=>"LB","聖露西亞"=>"LC","列支敦斯登"=>"LI","斯里蘭卡"=>"LK","賴比瑞亞"=>"LR","賴索托"=>"LS","立陶宛"=>"LT","盧森堡"=>"LU","拉脫維亞"=>"LV","利比亞"=>"LY","摩洛哥"=>"MA","摩納哥"=>"MC","摩爾多瓦"=>"MD","蒙特內哥羅"=>"ME","法屬聖馬丁"=>"MF","馬達加斯加"=>"MG","馬紹爾群島"=>"MH","北馬其頓"=>"MK","馬利"=>"ML","緬甸"=>"MM","蒙古"=>"MN","中國澳門特別行政區"=>"MO","北馬利安納群島"=>"MP","馬丁尼克"=>"MQ","茅利塔尼亞"=>"MR","蒙哲臘"=>"MS","馬爾他"=>"MT","模里西斯"=>"MU","馬爾地夫"=>"MV","馬拉威"=>"MW","墨西哥"=>"MX","馬來西亞"=>"MY","莫三比克"=>"MZ","納米比亞"=>"NA","新喀里多尼亞"=>"NC","尼日"=>"NE","諾福克島"=>"NF","奈及利亞"=>"NG","尼加拉瓜"=>"NI","荷蘭"=>"NL","挪威"=>"NO","尼泊爾"=>"NP","諾魯"=>"NR","紐埃島"=>"NU","紐西蘭"=>"NZ","阿曼"=>"OM","巴拿馬"=>"PA","秘魯"=>"PE","法屬玻里尼西亞"=>"PF","巴布亞紐幾內亞"=>"PG","菲律賓"=>"PH","巴基斯坦"=>"PK","波蘭"=>"PL","聖皮埃與密克隆群島"=>"PM","皮特肯群島"=>"PN","波多黎各"=>"PR","巴勒斯坦自治區"=>"PS","葡萄牙"=>"PT","帛琉"=>"PW","巴拉圭"=>"PY","卡達"=>"QA","留尼旺"=>"RE","羅馬尼亞"=>"RO","塞爾維亞"=>"RS","俄羅斯"=>"RU","盧安達"=>"RW","沙烏地阿拉伯"=>"SA","索羅門群島"=>"SB","塞席爾"=>"SC","蘇丹"=>"SD","瑞典"=>"SE","新加坡"=>"SG","聖赫勒拿島"=>"SH","斯洛維尼亞"=>"SI","挪威屬斯瓦巴及尖棉"=>"SJ","斯洛伐克"=>"SK","獅子山"=>"SL","聖馬利諾"=>"SM","塞內加爾"=>"SN","索馬利亞"=>"SO","蘇利南"=>"SR","南蘇丹"=>"SS","聖多美普林西比"=>"ST","薩爾瓦多"=>"SV","荷屬聖馬丁"=>"SX","敘利亞"=>"SY","史瓦帝尼"=>"SZ","土克斯及開科斯群島"=>"TC","查德"=>"TD","法屬南部屬地"=>"TF","多哥"=>"TG","泰國"=>"TH","塔吉克"=>"TJ","托克勞群島"=>"TK","東帝汶"=>"TL","土庫曼"=>"TM","突尼西亞"=>"TN","東加"=>"TO","土耳其"=>"TR","千里達及托巴哥"=>"TT","吐瓦魯"=>"TV","台灣"=>"TW","坦尚尼亞"=>"TZ","烏克蘭"=>"UA","烏干達"=>"UG","美國本土外小島嶼"=>"UM","美國"=>"US","烏拉圭"=>"UY","烏茲別克"=>"UZ","梵蒂岡"=>"VA","聖文森及格瑞那丁"=>"VC","委內瑞拉"=>"VE","英屬維京群島"=>"VG","美屬維京群島"=>"VI","越南"=>"VN","萬那杜"=>"VU","瓦利斯群島和富圖那群島"=>"WF","薩摩亞"=>"WS","葉門"=>"YE","馬約特島"=>"YT","南非"=>"ZA","尚比亞"=>"ZM","辛巴威"=>"ZW","安道尔"=>"AD","阿拉伯联合酋长国"=>"AE","安提瓜和巴布达"=>"AG","安圭拉"=>"AI","阿尔巴尼亚"=>"AL","亚美尼亚"=>"AM","南极洲"=>"AQ","美属萨摩亚"=>"AS","奥地利"=>"AT","澳大利亚"=>"AU","阿鲁巴"=>"AW","奥兰群岛"=>"AX","阿塞拜疆"=>"AZ","波斯尼亚和黑塞哥维那"=>"BA","巴巴多斯"=>"BB","孟加拉国"=>"BD","比利时"=>"BE","布基纳法索"=>"BF","保加利亚"=>"BG","布隆迪"=>"BI","贝宁"=>"BJ","圣巴泰勒米"=>"BL","百慕大"=>"BM","文莱"=>"BN","玻利维亚"=>"BO","荷属加勒比区"=>"BQ","巴哈马"=>"BS","布韦岛"=>"BV","博茨瓦纳"=>"BW","白俄罗斯"=>"BY","伯利兹"=>"BZ","科科斯（基林）群岛"=>"CC","刚果（金）"=>"CD","中非共和国"=>"CF","刚果（布）"=>"CG","科特迪瓦"=>"CI","库克群岛"=>"CK","喀麦隆"=>"CM","中国"=>"CN","哥伦比亚"=>"CO","哥斯达黎加"=>"CR","佛得角"=>"CV","库拉索"=>"CW","圣诞岛"=>"CX","塞浦路斯"=>"CY","德国"=>"DE","吉布提"=>"DJ","丹麦"=>"DK","多米尼加共和国"=>"DO","阿尔及利亚"=>"DZ","厄瓜多尔"=>"EC","爱沙尼亚"=>"EE","厄立特里亚"=>"ER","埃塞俄比亚"=>"ET","芬兰"=>"FI","斐济"=>"FJ","福克兰群岛"=>"FK","密克罗尼西亚"=>"FM","法罗群岛"=>"FO","法国"=>"FR","加蓬"=>"GA","英国"=>"GB","格林纳达"=>"GD","格鲁吉亚"=>"GE","法属圭亚那"=>"GF","根西岛"=>"GG","加纳"=>"GH","直布罗陀"=>"GI","格陵兰"=>"GL","冈比亚"=>"GM","几内亚"=>"GN","瓜德罗普"=>"GP","赤道几内亚"=>"GQ","希腊"=>"GR","南乔治亚和南桑威奇群岛"=>"GS","危地马拉"=>"GT","关岛"=>"GU","几内亚比绍"=>"GW","圭亚那"=>"GY","中国香港特别行政区"=>"HK","赫德岛和麦克唐纳群岛"=>"HM","洪都拉斯"=>"HN","克罗地亚"=>"HR","印度尼西亚"=>"ID","爱尔兰"=>"IE","马恩岛"=>"IM","英属印度洋领地"=>"IO","冰岛"=>"IS","意大利"=>"IT","泽西岛"=>"JE","牙买加"=>"JM","约旦"=>"JO","肯尼亚"=>"KE","吉尔吉斯斯坦"=>"KG","基里巴斯"=>"KI","科摩罗"=>"KM","圣基茨和尼维斯"=>"KN","朝鲜"=>"KP","韩国"=>"KR","开曼群岛"=>"KY","哈萨克斯坦"=>"KZ","老挝"=>"LA","圣卢西亚"=>"LC","列支敦士登"=>"LI","斯里兰卡"=>"LK","利比里亚"=>"LR","莱索托"=>"LS","卢森堡"=>"LU","拉脱维亚"=>"LV","利比亚"=>"LY","摩纳哥"=>"MC","摩尔多瓦"=>"MD","黑山"=>"ME","法属圣马丁"=>"MF","马达加斯加"=>"MG","马绍尔群岛"=>"MH","北马其顿"=>"MK","马里"=>"ML","缅甸"=>"MM","中国澳门特别行政区"=>"MO","北马里亚纳群岛"=>"MP","马提尼克"=>"MQ","毛里塔尼亚"=>"MR","蒙特塞拉特"=>"MS","马耳他"=>"MT","毛里求斯"=>"MU","马尔代夫"=>"MV","马拉维"=>"MW","马来西亚"=>"MY","莫桑比克"=>"MZ","纳米比亚"=>"NA","新喀里多尼亚"=>"NC","尼日尔"=>"NE","诺福克岛"=>"NF","尼日利亚"=>"NG","荷兰"=>"NL","尼泊尔"=>"NP","瑙鲁"=>"NR","纽埃"=>"NU","新西兰"=>"NZ","巴拿马"=>"PA","秘鲁"=>"PE","法属波利尼西亚"=>"PF","巴布亚新几内亚"=>"PG","菲律宾"=>"PH","波兰"=>"PL","圣皮埃尔和密克隆群岛"=>"PM","皮特凯恩群岛"=>"PN","巴勒斯坦领土"=>"PS","帕劳"=>"PW","卡塔尔"=>"QA","留尼汪"=>"RE","罗马尼亚"=>"RO","塞尔维亚"=>"RS","俄罗斯"=>"RU","卢旺达"=>"RW","沙特阿拉伯"=>"SA","所罗门群岛"=>"SB","塞舌尔"=>"SC","苏丹"=>"SD","圣赫勒拿"=>"SH","斯洛文尼亚"=>"SI","斯瓦尔巴和扬马延"=>"SJ","塞拉利昂"=>"SL","圣马力诺"=>"SM","塞内加尔"=>"SN","索马里"=>"SO","苏里南"=>"SR","南苏丹"=>"SS","圣多美和普林西比"=>"ST","萨尔瓦多"=>"SV","荷属圣马丁"=>"SX","叙利亚"=>"SY","斯威士兰"=>"SZ","特克斯和凯科斯群岛"=>"TC","乍得"=>"TD","法属南部领地"=>"TF","泰国"=>"TH","塔吉克斯坦"=>"TJ","托克劳"=>"TK","东帝汶"=>"TL","土库曼斯坦"=>"TM","突尼斯"=>"TN","汤加"=>"TO","特立尼达和多巴哥"=>"TT","图瓦卢"=>"TV","台湾"=>"TW","坦桑尼亚"=>"TZ","乌克兰"=>"UA","乌干达"=>"UG","美国本土外小岛屿"=>"UM","美国"=>"US","乌拉圭"=>"UY","乌兹别克斯坦"=>"UZ","梵蒂冈"=>"VA","圣文森特和格林纳丁斯"=>"VC","委内瑞拉"=>"VE","英属维尔京群岛"=>"VG","美属维尔京群岛"=>"VI","瓦努阿图"=>"VU","瓦利斯和富图纳"=>"WF","萨摩亚"=>"WS","也门"=>"YE","马约特"=>"YT","赞比亚"=>"ZM","津巴布韦"=>"ZW","香港"=>"HK","台北"=>"TW","臺灣"=>"TW","澳门"=>"MO","澳門"=>"MO","南韩"=>"KR","阿联酋"=>"AE","俄罗斯联邦"=>"RU","韓國"=>"KR","Kansas City"=>"US"}
def vint(data, offset)
  n=shift=0
  loop do
    b=data.getbyte(offset)
    n|=(b&127)<<shift
    offset+=1
    return n,offset if b<128
    shift+=7
  end
end

# V2Ray GeoIPList: country entries with repeated CIDR records.
def fields(data,offset,stop)
  while offset<stop
    tag,offset=vint(data,offset)
    n,offset=vint(data,offset)
    case tag&7
    when 2
      yield tag>>3,offset,n
      offset+=n
    when 0
      yield tag>>3,nil,n
    else
      raise 'invalid geo wire type'
    end
  end
  raise 'truncated geo file' unless offset==stop
end

def geo_lookup(servers)
  targets={4=>{},16=>{}}
  servers.uniq.each do |ip|
    if ip.match?(/\A(?:\d{1,3}\.){3}\d{1,3}\z/)
      a=ip.split('.').map(&:to_i)
      targets[4][a.pack('C*').unpack1('N')]=ip if a.max<256
    elsif ip.include?(':') && ip.match?(/\A[0-9a-fA-F:]+\z/)
      a,b=ip.split("::",-1).map{|part|part.split(":").map{|v|v.to_i(16)}}
      if b && a.size+b.size<8
        a+=([0]*(8-a.size-b.size))+b
      end
      targets[16][a.inject(0){|n,j|(n<<16)|j}]=ip if a.size==8
    end
  end
  sorted=targets.transform_values{|x|x.keys.sort}
  return {} if sorted.values.all?(&:empty?)
  matched=Hash.new{|h,k|h[k]=[]}
  data=File.binread(File.join(ROOT,'GeoIP.dat'))
  fields(data,0,data.size) do |tag,start,length|
    next unless tag==1
    cc=nil
    fields(data,start,start+length) do |field,j,l|
      if field==1
        cc=data.byteslice(j,l).force_encoding('UTF-8')
        break unless cc.match?(/\A[A-Z]{2}\z/)
      elsif field==2 && cc
        bytes=data.getbyte(j+1)
        next unless [4,16].include?(bytes)
        arr=sorted[bytes]
        next if arr.empty?
        raise 'bad cidr' unless data.getbyte(j)==10 && data.getbyte(j+2+bytes)==16
        first=bytes==4 ? data.unpack1('N',offset:j+2) : data.byteslice(j+2,16).unpack1('H*').to_i(16)
        next if first>arr.last
        pre,ep=vint(data,j+3+bytes)
        raise 'cidr length' unless ep==j+l && pre<=bytes*8
        limit=first+(1<<(bytes*8-pre))
        next if limit<=arr.first
        k=arr.bsearch_index{|t| t>=first}
        while k && k<arr.size && arr[k]<limit
          matched[targets[bytes][arr[k]]] << [pre,cc]
          k+=1
        end
      end
    end
  end
  raise 'GeoIP data missing' if data.size<1024
  matched.transform_values{|v|v.select{|n,c|n==v.map(&:first).max}.map(&:last).uniq}
end

def labels(name)
  tags=name.scan(/[🇦-🇿]{2}/).map{|flag|flag.codepoints.map{|v|v-127397}.pack('C*')}&ISO
  code=name[/\A([A-Z]{2})(?=[^A-Za-z0-9]|$)/,1]
  tags<<code if ISO.include?(code)
  if !name.ascii_only? || name.start_with?('Kansas City')
    prefix=name.sub(/\A[🇦-🇿 _-]+/,'').sub(/\A[A-Z]{2}(?=[^a-zA-Z0-9])/,'').sub(/\A[ _-]+/,'')
    hit=ZH.keys.select{|s|prefix.start_with?(s)}.max_by(&:size)
    tags<<ZH[hit] if hit
  end
  tags.uniq
end

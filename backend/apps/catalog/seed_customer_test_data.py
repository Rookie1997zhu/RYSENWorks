"""一次性脚本：补全现有客户测试字段，并为每个客户挂最终客户。"""

from apps.catalog.models import Customer, EndCustomer

# 按现有客户 id 填充；未列出的客户走通用模板
CUSTOMER_SEED = {
    7: {
        "name": "瑞升贸易",
        "name_en": "Rysen Trading Co., Ltd.",
        "name_ko": "리슨무역",
        "address": "广东省深圳市南山区科技园南路88号A座12楼",
        "address_en": "12F, Building A, 88 Keji South Rd, Nanshan, Shenzhen, China",
        "address_ko": "중국 선전시 난산구 커지남로 88 A동 12층",
        "postal_code": "518057",
        "contact": "张明",
        "phone": "+86-755-8888-1001",
    },
    8: {
        "name": "首尔电子",
        "name_en": "Seoul Electronics Inc.",
        "name_ko": "서울전자",
        "address": "韩国首尔特别市江南区德黑兰路123",
        "address_en": "123 Teheran-ro, Gangnam-gu, Seoul, Korea",
        "address_ko": "대한민국 서울특별시 강남구 테헤란로 123",
        "postal_code": "06236",
        "contact": "김민수",
        "phone": "+82-2-555-2002",
    },
    6: {
        "name": "HelloMisterLEE",
        "name_en": "Hello Mister LEE Co., Ltd.",
        "name_ko": "헬로미스터리",
        "address": "上海市浦东新区张江路66号",
        "address_en": "66 Zhangjiang Rd, Pudong, Shanghai, China",
        "address_ko": "중국 상하이시 푸동신구 장장로 66",
        "postal_code": "201203",
        "contact": "Lee Junho",
        "phone": "+86-21-6666-3003",
    },
    14: {
        "name": "TechNova",
        "name_en": "TechNova Global Ltd.",
        "name_ko": "테크노바",
        "address": "江苏省苏州市工业园区星湖街328号",
        "address_en": "328 Xinghu St, SIP, Suzhou, Jiangsu, China",
        "address_ko": "중국 장쑤성 쑤저우 공업단지 싱후가 328",
        "postal_code": "215123",
        "contact": "王芳",
        "phone": "+86-512-7777-4004",
    },
    9: {
        "name": "Busan Marine Parts",
        "name_en": "Busan Marine Parts Co.",
        "name_ko": "부산마린파츠",
        "address": "韩国釜山广域市海云台区海云台路45",
        "address_en": "45 Haeundae-ro, Haeundae-gu, Busan, Korea",
        "address_ko": "대한민국 부산광역시 해운대구 해운대로 45",
        "postal_code": "48058",
        "contact": "박지훈",
        "phone": "+82-51-555-5005",
    },
    10: {
        "name": "Incheon Beauty",
        "name_en": "Incheon Beauty Supply",
        "name_ko": "인천뷰티",
        "address": "韩国仁川广域市延寿区松岛国际贸易中心",
        "address_en": "Songdo Trade Center, Yeonsu-gu, Incheon, Korea",
        "address_ko": "대한민국 인천광역시 연수구 송도국제무역센터",
        "postal_code": "21998",
        "contact": "최유진",
        "phone": "+82-32-555-6006",
    },
    11: {
        "name": "Daegu Industrial",
        "name_en": "Daegu Industrial Trading",
        "name_ko": "대구인더스트리얼",
        "address": "韩国大邱广域市达西区城西路77",
        "address_en": "77 Seongseo-ro, Dalseo-gu, Daegu, Korea",
        "address_ko": "대한민국 대구광역시 달서구 성서로 77",
        "postal_code": "42709",
        "contact": "정하늘",
        "phone": "+82-53-555-7007",
    },
    12: {
        "name": "绑定公司A",
        "name_en": "Bound Company A Ltd.",
        "name_ko": "바인딩회사A",
        "address": "北京市朝阳区建国路88号SOHO现代城",
        "address_en": "SOHO Modern City, 88 Jianguo Rd, Chaoyang, Beijing, China",
        "address_ko": "중국 베이징시 차오양구 젠궈로 88 SOHO",
        "postal_code": "100022",
        "contact": "赵强",
        "phone": "+86-10-8888-1111",
    },
    13: {
        "name": "其它公司B",
        "name_en": "Other Company B Ltd.",
        "name_ko": "기타회사B",
        "address": "广州市天河区珠江新城花城大道68号",
        "address_en": "68 Huacheng Ave, Zhujiang New Town, Tianhe, Guangzhou, China",
        "address_ko": "중국 광저우시 톈허구 주장신성 화청대로 68",
        "postal_code": "510623",
        "contact": "陈丽",
        "phone": "+86-20-8888-2222",
    },
}

END_CUSTOMER_SEED = {
    7: [
        {
            "name": "瑞升终端门店深圳",
            "name_en": "Rysen Retail SZ",
            "name_ko": "리슨매장심천",
            "address": "深圳市福田区华强北路1号",
            "address_en": "1 Huaqiang North Rd, Futian, Shenzhen, China",
            "address_ko": "중국 선전시 푸톈구 화창베이로 1",
            "postal_code": "518031",
            "contact": "李店长",
            "phone": "+86-755-1111-0001",
        },
        {
            "name": "瑞升终端门店东莞",
            "name_en": "Rysen Retail DG",
            "name_ko": "리슨매장동관",
            "address": "东莞市南城区鸿福路66号",
            "address_en": "66 Hongfu Rd, Nancheng, Dongguan, China",
            "address_ko": "중국 둥관시 난청구 홍푸로 66",
            "postal_code": "523000",
            "contact": "周店长",
            "phone": "+86-769-1111-0002",
        },
    ],
    8: [
        {
            "name": "首尔电子江南店",
            "name_en": "Seoul Electronics Gangnam",
            "name_ko": "서울전자강남점",
            "address": "首尔特别市江南区论岘路20",
            "address_en": "20 Nonhyeon-ro, Gangnam-gu, Seoul, Korea",
            "address_ko": "대한민국 서울특별시 강남구 논현로 20",
            "postal_code": "06050",
            "contact": "이서연",
            "phone": "+82-2-555-2101",
        }
    ],
    12: [
        {
            "name": "绑定公司A最终客户1",
            "name_en": "Bound A End Customer 1",
            "name_ko": "바인딩A최종고객1",
            "address": "北京市海淀区中关村大街1号",
            "address_en": "1 Zhongguancun St, Haidian, Beijing, China",
            "address_ko": "중국 베이징시 하이뎬구 중관춘대로 1",
            "postal_code": "100080",
            "contact": "孙最终",
            "phone": "+86-10-6666-1001",
        }
    ],
    13: [
        {
            "name": "其它公司B最终客户1",
            "name_en": "Other B End Customer 1",
            "name_ko": "기타B최종고객1",
            "address": "广州市越秀区中山路100号",
            "address_en": "100 Zhongshan Rd, Yuexiu, Guangzhou, China",
            "address_ko": "중국 광저우시 웨슈구 중산로 100",
            "postal_code": "510030",
            "contact": "钱最终",
            "phone": "+86-20-6666-2002",
        }
    ],
}


def genericSeed(customer: Customer, index: int) -> dict:
    return {
        "name": customer.name or f"Test Customer {index}",
        "name_en": f"Test Customer {index} Co., Ltd.",
        "name_ko": f"테스트고객{index}",
        "address": f"测试市测试区测试路{index}号",
        "address_en": f"{index} Test Road, Test District, Test City, China",
        "address_ko": f"중국 테스트시 테스트구 테스트로 {index}",
        "postal_code": f"{100000 + index}",
        "contact": f"联系人{index}",
        "phone": f"+86-138-{index:04d}-0000",
    }


def run():
    updated = 0
    end_created = 0
    end_updated = 0

    for customer in Customer.objects.order_by("id"):
        payload = CUSTOMER_SEED.get(customer.id)
        if not payload:
            payload = genericSeed(customer, customer.id)

        # name 唯一：若目标 name 已被其它客户占用，保留原 name，其余字段照填
        desired_name = payload["name"]
        conflict = (
            Customer.objects.filter(name=desired_name).exclude(pk=customer.id).exists()
        )
        if conflict:
            payload = {**payload, "name": customer.name}

        for key, value in payload.items():
            setattr(customer, key, value)
        customer.save()
        updated += 1

        for end_payload in END_CUSTOMER_SEED.get(customer.id, []):
            end_obj, created = EndCustomer.objects.update_or_create(
                customer=customer,
                name=end_payload["name"],
                defaults={k: v for k, v in end_payload.items() if k != "name"},
            )
            if created:
                end_created += 1
            else:
                end_updated += 1

        # 未在表中指定最终客户的，补一个默认最终客户，方便出货单测试
        if customer.id not in END_CUSTOMER_SEED:
            default_name = f"{customer.name}-最终客户"
            _, created = EndCustomer.objects.update_or_create(
                customer=customer,
                name=default_name,
                defaults={
                    "name_en": f"{customer.name_en} End Customer",
                    "name_ko": f"{customer.name_ko}최종",
                    "address": customer.address,
                    "address_en": customer.address_en,
                    "address_ko": customer.address_ko,
                    "postal_code": customer.postal_code,
                    "contact": f"{customer.contact}-EC",
                    "phone": customer.phone,
                },
            )
            if created:
                end_created += 1
            else:
                end_updated += 1

    print(f"customers_updated={updated}")
    print(f"end_customers_created={end_created}")
    print(f"end_customers_updated={end_updated}")
    print(f"customers_total={Customer.objects.count()}")
    print(f"end_customers_total={EndCustomer.objects.count()}")
    for c in Customer.objects.order_by("id"):
        print(
            c.id,
            c.name,
            "|",
            c.name_en,
            "/",
            c.name_ko,
            "|",
            c.contact,
            c.phone,
            "| ends=",
            c.end_customers.count(),
        )


if __name__ == "__main__":
    run()

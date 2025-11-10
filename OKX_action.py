import okx.Account as Account
import okx.Trade as Trade
import okx.PublicData as PublicData

class OKXTrader:
    def __init__(self, api_key, api_secret_key, passphrase, flag='0'):
        """
        初始化OKX交易类
        :param api_key: 您的API Key
        :param api_secret_key: 您的API Secret Key
        :param passphrase: 您的API Passphrase
        :param flag: '0'代表真实交易, '1'代表模拟盘
        """
        self.api_key = api_key
        self.api_secret_key = api_secret_key
        self.passphrase = passphrase
        self.flag = flag  # '0': real trading, '1': demo trading

        # 初始化API客户端
        self.account_api = Account.AccountAPI(api_key, api_secret_key, passphrase, False, flag)
        self.trade_api = Trade.TradeAPI(api_key, api_secret_key, passphrase, False, flag)
        self.public_api = PublicData.PublicAPI(api_key, api_secret_key, passphrase, False, flag)

    def get_trading_rules(self, instType='SWAP'):
        """
        获取指定类型产品的所有交易规则
        :param instType: 'SWAP', 'SPOT', 'FUTURES', 'OPTION'
        :return: 包含所有产品规则的字典
        """
        try:
            result = self.public_api.get_instruments(instType=instType)
            if result['code'] == '0':
                rules = {item['instId']: item for item in result['data']}
                print(f"✅ 成功获取 {len(rules)} 个 {instType} 产品的交易规则。")
                return rules
            else:
                print(f"❌ 获取交易规则失败: {result['msg']}")
                return None
        except Exception as e:
            print(f"❌ 调用API获取交易规则时发生错误: {e}")
            return None

    def get_ticker(self, instId):
        """
        获取单个产品的最新标记价格信息
        :param instId: 产品ID, e.g., "BTC-USDT-SWAP"
        :return: Ticker信息字典, 或在失败时返回None
        """
        try:
            # 使用 get_mark_price 获取标记价格, 因为 get_ticker 在某些SDK版本中可能不存在
            result = self.public_api.get_mark_price(instType='SWAP', instId=instId)
            if result['code'] == '0' and result['data']:
                # 返回的数据结构中，价格字段是 markPx
                return result['data'][0]
            else:
                print(f"❌ 获取标记价格失败 ({instId}): {result.get('msg', '未知错误')}")
                return None
        except Exception as e:
            print(f"❌ 调用API获取标记价格时发生错误 ({instId}): {e}")
            return None

    def get_market_ticker(self, instType, instFamily=None, instId=None):
        """
        获取市场最新价格
        :param instId: 产品ID, e.g., "BTC-USDT"
        :return: 市场最新价格信息
        """
        result = self.public_api.get_instruments(instType=instType, instFamily=instFamily, instId=instId)
        return result

    def get_account_balance(self, ccy=None):
        """
        查询账户余额
        :param ccy: 币种，如 'USDT'。如果为None，则返回所有非零余额。
        :return: 账户余额信息
        """
        result = self.account_api.get_account_balance(ccy=ccy)
        return result

    def get_positions(self, instType='SWAP', instId=None):
        """
        查询持仓信息
        :param instType: 产品类型, 'MARGIN', 'SWAP', 'FUTURES', 'OPTION'
        :param instId: 产品ID, 如 'BTC-USDT-SWAP'
        :return: 持仓信息
        """
        result = self.account_api.get_positions(instType=instType, instId=instId)
        return result

    def place_spot_order(self, instId, tdMode, side, ordType, sz):
        """
        下现货订单
        :param instId: 产品ID, e.g., "BTC-USDT"
        :param tdMode: 交易模式, 'cash' (非保证金模式), 'cross', 'isolated'
        :param side: 'buy' or 'sell'
        :param ordType: 'market', 'limit', 'post_only', 'fok', 'ioc'
        :param sz: 委托数量
        :return: 下单结果
        """
        result = self.trade_api.place_order(
            instId=instId,
            tdMode=tdMode,
            side=side,
            ordType=ordType,
            sz=sz
        )
        return result
    
    def sell_spot(self, instId, sz, ordType='market'):
        """
        卖出现货
        :param instId: 产品ID, e.g., "BTC-USDT"
        :param sz: 卖出数量（币的数量，例如卖出0.001个BTC）
        :param ordType: 订单类型，默认为'market'市价单
        :return: 卖出结果
        """
        result = self.trade_api.place_order(
            instId=instId,
            tdMode='cash',  # 现货交易使用cash模式
            side='sell',
            ordType=ordType,
            sz=sz
        )
        return result

    def set_position_mode(self, posMode):
        """
        设置持仓模式
        :param posMode: 'long_short_mode' (双向持仓) or 'net_mode' (单向持仓)
        :return: API调用结果
        """
        try:
            result = self.account_api.set_position_mode(posMode=posMode)
            if result['code'] == '0':
                print(f"✅ 成功将持仓模式设置为: {posMode}")
            else:
                # 58211: The position mode is the same as the setting
                if result.get('data') and len(result['data']) > 0 and result['data'][0].get('sCode') == '58211':
                    print(f"ℹ️  持仓模式已经是 {posMode}，无需更改。")
                else:
                    print(f"❌ 设置持仓模式失败: {result}")
            return result
        except Exception as e:
            print(f"⚠️  调用API设置持仓模式时发生错误: {e}，可能模式已经正确")
            return None

    def place_futures_order(self, instId, tdMode, side, ordType, sz, lever='10', posSide='net', px=None):
        """
        下合约订单 (兼容开仓和平仓, 适用于单向持仓模式)
        :param instId: 产品ID
        :param tdMode: 交易模式 ('cross', 'isolated')
        :param side: 'buy' (开多/平空), 'sell' (开空/平多)
        :param ordType: 'market', 'limit', etc.
        :param sz: 委托数量（张）
        :param lever: 杠杆倍数
        :param posSide: 持仓方向, 对于单向持仓模式，应为 'net'
        :param px: 价格 (仅适用于限价单)
        :return: 下单结果
        """
        # 0. 设置持仓模式
        # 根据 posSide 判断应该设置何种模式
        if posSide == 'net':
            self.set_position_mode(posMode='net_mode')
        else:
            # 如果是 'long' or 'short', 则需要双向持仓模式
            self.set_position_mode(posMode='long_short_mode')

        # 1. 设置杠杆
        # 在双向持仓模式下，为特定方向（long/short）设置杠杆
        # 在单向持仓模式下，posSide 省略
        set_leverage_params = {
            'instId': instId,
            'lever': lever,
            'mgnMode': tdMode
        }
        if posSide in ['long', 'short']:
            set_leverage_params['posSide'] = posSide

        try:
            set_leverage_result = self.account_api.set_leverage(**set_leverage_params)
            # 51000: "Leverage is already the same as the setting"
            if set_leverage_result['code'] == '0':
                print(f"✅ 成功为 {instId} ({posSide if posSide != 'net' else 'net'}) 设置杠杆为 {lever}x")
            elif set_leverage_result['code'] == '51000':
                print(f"ℹ️  杠杆已经是 {lever}x，无需更改。")
            else:
                 print(f"⚠️  设置杠杆时遇到问题 (Code: {set_leverage_result['code']}): {set_leverage_result['msg']}. 尝试继续下单...")
        except Exception as e:
            print(f"⚠️ 设置杠杆时发生异常: {e}. 尝试继续下单...")

        # 2. 准备下单参数
        place_order_params = {
            'instId': instId,
            'tdMode': tdMode,
            'side': side,
            'ordType': ordType,
            'sz': sz,
            'posSide': posSide
        }
        
        # 如果是限价单，添加价格参数
        if ordType.lower() == 'limit' and px is not None:
            place_order_params['px'] = str(px)

        print(f"准备下单, 参数: {place_order_params}")
        result = self.trade_api.place_order(**place_order_params)
        return result


    def cancel_order(self, instId, ordId):
        """
        撤销订单
        :param instId: 产品ID
        :param ordId: 订单ID
        :return: 撤单结果
        """
        result = self.trade_api.cancel_order(instId=instId, ordId=ordId)
        return result


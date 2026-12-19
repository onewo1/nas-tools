# coding: utf-8
import base64
import re

import log
from app.mediaserver.client._base import _IMediaClient
from app.utils import RequestUtils, ExceptionUtils
from app.utils.types import MediaServerType
from config import Config


class Kodi(_IMediaClient):
    """
    Kodi 播放器（JSON-RPC 控制端）

    Kodi 没有 Plex/Emby/Jellyfin 那样的媒体库服务端语义，所以这里只实现两类能力：
      1、连通性检测（配置页的"测试"按钮）
      2、播放控制：推送指定媒体文件播放、暂停、停止、音量、查询当前播放
    媒体库相关的抽象方法全部以空值返回，保证 Kodi 被选为媒体服务器时不会抛异常。
    """

    # 媒体服务器ID
    client_id = "kodi"
    # 媒体服务器类型
    client_type = MediaServerType.KODI
    # 媒体服务器名称
    client_name = MediaServerType.KODI.value

    # 私有属性
    _client_config = {}
    _host = None
    _username = None
    _password = None
    _path_mapping = []

    def __init__(self, config=None):
        self._client_config = config or Config().get_config('kodi') or {}
        self.init_config()

    def init_config(self):
        self._host = None
        self._path_mapping = []
        if not self._client_config:
            return
        host = self._client_config.get('host')
        port = self._client_config.get('port')
        self._username = self._client_config.get('username')
        self._password = self._client_config.get('password')
        self._path_mapping = self.__parse_path_mapping(self._client_config.get('path_mapping'))
        if host:
            host = str(host).strip()
            if not host.startswith('http'):
                host = "http://" + host
            host = host.rstrip('/')
            # host 里没带端口时才补 port
            if port and not re.search(r':\d+$', host.split('//', 1)[-1]):
                host = "%s:%s" % (host, str(port).strip())
            self._host = host

    @staticmethod
    def __parse_path_mapping(text):
        """
        解析路径映射，支持换行或逗号分隔，格式：宿主机路径=Kodi可见路径
        例如：/vol1/media=smb://nas/media
        """
        mapping = []
        if not text:
            return mapping
        for line in str(text).replace(',', '\n').replace('；', '\n').split('\n'):
            line = line.strip()
            if not line or '=' not in line:
                continue
            src, _, dst = line.partition('=')
            src, dst = src.strip(), dst.strip()
            if src and dst:
                mapping.append((src, dst))
        return mapping

    def __rpc_url(self):
        return "%s/jsonrpc" % self._host if self._host else None

    def __rpc(self, method, params=None, timeout=8):
        """
        调用 Kodi JSON-RPC
        :return: result 内容，失败返回 None
        """
        url = self.__rpc_url()
        if not url:
            return None
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "id": 1
        }
        if params is not None:
            payload["params"] = params
        headers = {"Content-Type": "application/json"}
        if self._username:
            token = base64.b64encode(
                ("%s:%s" % (self._username, self._password or '')).encode("utf-8")
            ).decode("utf-8")
            headers["Authorization"] = "Basic %s" % token
        try:
            res = RequestUtils(headers=headers, timeout=timeout).post_res(url, json=payload)
            if res is None:
                log.warn("【Kodi】无法连接 %s" % url)
                return None
            if res.status_code == 401:
                log.warn("【Kodi】认证失败，请检查用户名和密码")
                return None
            if res.status_code >= 400:
                log.warn("【Kodi】请求失败，状态码：%s" % res.status_code)
                return None
            ret = res.json()
            if ret.get("error"):
                log.warn("【Kodi】%s 返回错误：%s" % (method, ret.get("error")))
                return None
            return ret.get("result")
        except Exception as e:
            ExceptionUtils.exception_traceback(e)
            return None

    def __map_path(self, path):
        """
        把宿主机上的文件路径映射成 Kodi 能访问的路径（如 smb:// 或 nfs://）
        """
        if not path:
            return path
        for src, dst in self._path_mapping:
            if path.startswith(src):
                return dst.rstrip('/') + path[len(src):]
        return path

    ####################################
    # 播放控制
    ####################################
    def play(self, path, start_position=None):
        """
        推送媒体文件到 Kodi 播放
        :param path: 媒体文件路径（本地/NAS 路径，会按路径映射转换）
        :param start_position: 起始播放秒数，可为空
        :return: True/False
        """
        if not path:
            return False
        kodi_path = self.__map_path(path)
        item = {"file": kodi_path}
        if start_position:
            item["options"] = {"resume": True}
        return self.__rpc("Player.Open", {"item": item}) is not None

    def play_pause(self, playerid=1):
        """
        切换播放/暂停
        """
        return self.__rpc("Player.PlayPause", {"playerid": playerid}) is not None

    def stop(self, playerid=1):
        """
        停止播放
        """
        return self.__rpc("Player.Stop", {"playerid": playerid}) is not None

    def seek(self, percentage, playerid=1):
        """
        按百分比跳转
        """
        try:
            percentage = max(0.0, min(100.0, float(percentage)))
        except (TypeError, ValueError):
            return False
        return self.__rpc("Player.Seek",
                          {"playerid": playerid, "value": percentage}) is not None

    def set_volume(self, volume):
        """
        设置音量 0-100
        """
        try:
            volume = int(float(volume))
        except (TypeError, ValueError):
            return False
        volume = max(0, min(100, volume))
        return self.__rpc("Application.SetVolume", {"volume": volume}) is not None

    def get_active_players(self):
        """
        获取当前活动的播放器
        """
        return self.__rpc("Player.GetActivePlayers") or []

    def get_playing_item(self):
        """
        获取当前正在播放的条目信息
        """
        players = self.get_active_players()
        if not players:
            return {}
        playerid = players[0].get("playerid", 1)
        result = self.__rpc("Player.GetItem", {
            "playerid": playerid,
            "properties": ["title", "artist", "album", "showtitle", "season", "episode",
                           "file", "thumbnail", "runtime", "year"]
        })
        if not result:
            return {}
        item = result.get("item") or {}
        item["playerid"] = playerid
        item["player_type"] = players[0].get("type")
        props = self.__rpc("Player.GetProperties", {
            "playerid": playerid,
            "properties": ["percentage", "time", "total time", "speed"]
        })
        if props:
            item["percentage"] = props.get("percentage")
            item["position"] = self.__time_to_seconds(props.get("time"))
            item["seek_speed"] = props.get("speed")
        return item

    @staticmethod
    def __time_to_seconds(time_dict):
        if not time_dict:
            return 0
        return (time_dict.get("hours", 0) * 3600
                + time_dict.get("minutes", 0) * 60
                + time_dict.get("seconds", 0))

    def get_version(self):
        """
        获取 Kodi 版本信息
        """
        return self.__rpc("Application.GetProperties",
                          {"properties": ["version", "name", "volume", "muted"]})

    ####################################
    # _IMediaClient 抽象接口
    ####################################
    @classmethod
    def match(cls, ctype):
        return True if ctype in [cls.client_id, cls.client_type, cls.client_name] else False

    def get_type(self):
        return self.client_type

    def get_status(self):
        """
        测试连通性
        """
        if not self._host:
            log.warn("【Kodi】未配置 Kodi 地址")
            return False
        result = self.__rpc("JSONRPC.Ping")
        if result != "pong":
            log.warn("【Kodi】连接失败：%s" % (self.__rpc_url() or ''))
            return False
        info = self.get_version() or {}
        version = info.get("version") or {}
        if isinstance(version, dict):
            version = "%s.%s.%s" % (version.get("major", 0),
                                    version.get("minor", 0),
                                    version.get("patch", 0))
        log.info("【Kodi】连接成功，版本：%s" % (version or 'unknown'))
        return True

    def get_user_count(self):
        return 0

    def get_activity_log(self, num):
        return []

    def get_medias_count(self):
        return 0, 0, 0

    def get_movies(self, title, year):
        return []

    def get_tv_episodes(self, item_id=None, title=None, year=None, tmdbid=None, season=None):
        return []

    def get_no_exists_episodes(self, meta_info, season, total_num):
        return []

    def get_remote_image_by_id(self, item_id, image_type):
        return ""

    def get_local_image_by_id(self, item_id):
        return ""

    def refresh_root_library(self):
        # 刷新 Kodi 视频库
        self.__rpc("VideoLibrary.Scan")

    def refresh_library_by_items(self, items):
        self.__rpc("VideoLibrary.Scan")

    def get_libraries(self):
        return []

    def get_items(self, parent):
        return []

    def get_play_url(self, item_id):
        """
        Kodi 没有网页播放地址，返回空
        """
        return ""

    def get_playing_sessions(self):
        return []

    def get_webhook_message(self, message):
        return None
